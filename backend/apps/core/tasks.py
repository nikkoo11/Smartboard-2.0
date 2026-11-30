from django.utils import timezone
from django.db import transaction
import logging

from .models import ProcessingTask, LessonSession
from .processing_service import process_session_automatically, SessionProcessingError

logger = logging.getLogger(__name__)


def enqueue_process_session(session_id):
    """Enqueue a session processing task."""
    with transaction.atomic():
        # Check if there's already a pending/running task for this session
        existing = ProcessingTask.objects.filter(
            session_id=session_id,
            status__in=['pending', 'running']
        ).first()
        if existing:
            logger.info('Task already exists for session %s: %s', session_id, existing.id)
            return existing

        task = ProcessingTask.objects.create(
            session_id=session_id,
            task_type='process_session',
            status='pending',
        )
    logger.info('Enqueued processing task %s for session %s', task.id, session_id)
    return task


def enqueue_retry_session(session_id):
    """Enqueue a session retry task."""
    with transaction.atomic():
        # Check if there's already a pending/running task for this session
        existing = ProcessingTask.objects.filter(
            session_id=session_id,
            status__in=['pending', 'running']
        ).first()
        if existing:
            logger.info('Retry task already exists for session %s: %s', session_id, existing.id)
            return existing

        task = ProcessingTask.objects.create(
            session_id=session_id,
            task_type='retry_session',
            status='pending',
        )
    logger.info('Enqueued retry task %s for session %s', task.id, session_id)
    return task