import time
import logging
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.db import transaction

from apps.core.models import ProcessingTask, LessonSession
from apps.core.processing_service import process_session_automatically, SessionProcessingError

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'Process background processing tasks (run as a worker)'

    def add_arguments(self, parser):
        parser.add_argument(
            '--interval',
            type=int,
            default=5,
            help='Poll interval in seconds (default: 5)'
        )
        parser.add_argument(
            '--once',
            action='store_true',
            help='Process pending tasks once and exit'
        )

    def handle(self, *args, **options):
        interval = options['interval']
        once = options['once']

        self.stdout.write(self.style.SUCCESS('Starting background task worker...'))
        self.stdout.write(f'Poll interval: {interval}s')
        if once:
            self.stdout.write('Running once mode')

        while True:
            try:
                self.process_pending_tasks()
            except Exception as e:
                logger.exception('Error in task worker')
                self.stderr.write(f'Worker error: {e}')

            if once:
                break

            time.sleep(interval)

    def process_pending_tasks(self):
        """Find and process the next pending task."""
        # Use select_for_update to prevent multiple workers picking the same task
        with transaction.atomic():
            task = ProcessingTask.objects.select_for_update(skip_locked=True).filter(
                status='pending'
            ).order_by('created_at').first()

            if not task:
                return

            # Mark as running
            task.status = 'running'
            task.started_at = timezone.now()
            task.save(update_fields=['status', 'started_at'])

        self.stdout.write(f'Processing task {task.id} ({task.task_type}) for session {task.session_id}')

        try:
            if task.task_type == 'process_session':
                result = process_session_automatically(task.session_id)
            elif task.task_type == 'retry_session':
                # For retry, we need to reset the session status first
                session = LessonSession.objects.get(pk=task.session_id)
                session.processing_status = 'pending'
                session.processing_error = ''
                session.processing_started_at = timezone.now()
                session.retry_count += 1
                session.save(update_fields=['processing_status', 'processing_error', 'processing_started_at', 'retry_count'])
                result = process_session_automatically(task.session_id)
            else:
                raise ValueError(f'Unknown task type: {task.task_type}')

            if isinstance(result, dict) and result.get('status') == 'failed':
                self.handle_task_failure(
                    task,
                    result.get('error') or 'Session processing failed',
                    result.get('stage'),
                )
                return

            # Mark task as completed
            with transaction.atomic():
                task = ProcessingTask.objects.select_for_update().get(pk=task.pk)
                task.status = 'completed'
                task.completed_at = timezone.now()
                task.save(update_fields=['status', 'completed_at'])

            self.stdout.write(self.style.SUCCESS(f'Task {task.id} completed: {result}'))

        except SessionProcessingError as exc:
            self.handle_task_failure(task, str(exc), exc.stage)
        except Exception as exc:
            logger.exception(f'Task {task.id} failed with unexpected error')
            self.handle_task_failure(task, str(exc))

    def handle_task_failure(self, task, error_message, stage=None):
        """Mark task as failed and update session."""
        with transaction.atomic():
            task = ProcessingTask.objects.select_for_update().get(pk=task.pk)
            task.status = 'failed'
            task.error_message = error_message[:500]
            task.stage = 'failed'
            task.error_summary = error_message[:60]
            task.completed_at = timezone.now()
            task.save(update_fields=[
                'status', 'error_message', 'stage', 'error_summary', 'completed_at',
            ])

        self.stderr.write(self.style.ERROR(f'Task {task.id} failed: {error_message}'))
