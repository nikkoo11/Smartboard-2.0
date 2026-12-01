import contextlib
import io
import json
import os
import tempfile
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from google.genai.errors import APIError
from rest_framework.test import APIClient

from apps.core import ocr_service
from apps.core.models import Capture, Course, LessonSession, TeacherProfile


def _response(text='Recognized text'):
    return SimpleNamespace(
        text=text,
        model_version='gemini-3.1-flash-lite-001',
        response_id='response-123',
        candidates=[SimpleNamespace(finish_reason='STOP')],
        usage_metadata=SimpleNamespace(
            prompt_token_count=21,
            candidates_token_count=8,
            thoughts_token_count=2,
            cached_content_token_count=3,
            total_token_count=34,
        ),
    )


def _api_error(code, status, details=None, headers=None):
    body = {
        'error': {
            'code': code,
            'status': status,
            'details': details or [],
        },
    }
    response = SimpleNamespace(
        headers=headers or {},
        status_code=code,
    )
    return APIError(code, body, response=response)


def _per_minute_quota():
    return [{
        '@type': 'type.googleapis.com/google.rpc.QuotaFailure',
        'violations': [{
            'quotaId': 'GenerateRequestsPerMinutePerProjectPerModel',
            'description': 'Requests per minute limit exceeded.',
        }],
    }]


class GeminiOCRServiceTests(SimpleTestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.image_path = os.path.join(self.temp_dir.name, 'board.jpg')
        with open(self.image_path, 'wb') as image_file:
            image_file.write(b'mocked image bytes')

    def _client(self, client_factory, side_effect=None, response=None):
        client = MagicMock()
        client.__enter__.return_value = client
        if side_effect is not None:
            client.models.generate_content.side_effect = side_effect
        else:
            client.models.generate_content.return_value = response or _response()
        client_factory.return_value = client
        return client

    def _run(self, **kwargs):
        with patch.dict(os.environ, {
            'GEMINI_API_KEY': 'test-key-not-a-real-credential',
            'GEMINI_OCR_MODEL': 'gemini-3.1-flash-lite',
            'GEMINI_OCR_TIMEOUT_MS': '180000',
        }):
            return ocr_service.run_gemini_ocr(self.image_path, **kwargs)

    def test_success_logs_usage_and_resolved_model_and_preserves_api_shape(self):
        with patch('google.genai.Client') as client_factory:
            client = self._client(client_factory, response=_response())
            with patch.dict(os.environ, {
                'GEMINI_API_KEY': 'test-key-not-a-real-credential',
                'GEMINI_OCR_MODEL': 'gemini-3.1-flash-lite',
                'GEMINI_OCR_TIMEOUT_MS': '180000',
            }):
                with self.assertLogs('smartboard.gemini_ocr', level='INFO') as logs:
                    result = ocr_service.run_gemini_ocr(
                        self.image_path,
                        model='gemini-2.0-flash',
                        capture_id=42,
                    )

        self.assertEqual(
            result,
            {
                'text': 'Recognized text',
                'engine': 'gemini',
                'model': 'gemini-3.1-flash-lite',
            },
        )
        self.assertEqual(client_factory.call_count, 1)
        request = client.models.generate_content.call_args
        self.assertEqual(request.kwargs['model'], 'gemini-3.1-flash-lite')
        http_options = client_factory.call_args.kwargs['http_options']
        self.assertEqual(http_options.timeout, 45000)
        self.assertEqual(http_options.retry_options.attempts, 1)

        record = json.loads(logs.records[0].getMessage())
        self.assertEqual(record['capture_id'], '42')
        self.assertEqual(record['resolved_model'], 'gemini-3.1-flash-lite-001')
        self.assertEqual(record['response_id'], 'response-123')
        self.assertEqual(record['prompt_token_count'], 21)
        self.assertEqual(record['candidates_token_count'], 8)
        self.assertEqual(record['thoughts_token_count'], 2)
        self.assertEqual(record['cached_content_token_count'], 3)
        self.assertEqual(record['total_token_count'], 34)
        self.assertEqual(record['finish_reason'], 'STOP')
        self.assertNotIn('test-key-not-a-real-credential', logs.records[0].getMessage())

    def test_model_override_is_ignored_and_only_one_configured_model_is_used(self):
        with patch('google.genai.Client') as client_factory:
            client = self._client(client_factory, response=_response())
            self._run(model='unsupported-legacy-model')

        self.assertEqual(client_factory.call_count, 1)
        self.assertEqual(
            client.models.generate_content.call_args.kwargs['model'],
            'gemini-3.1-flash-lite',
        )

    def test_empty_response_is_logged_and_keeps_existing_error_behavior(self):
        empty_response = SimpleNamespace(
            text='',
            model_version='gemini-3.1-flash-lite-001',
            response_id='empty-response',
            candidates=[],
            usage_metadata=None,
        )
        with patch('google.genai.Client') as client_factory:
            self._client(client_factory, response=empty_response)
            with patch.dict(os.environ, {
                'GEMINI_API_KEY': 'test-key-not-a-real-credential',
                'GEMINI_OCR_MODEL': 'gemini-3.1-flash-lite',
            }):
                with self.assertLogs('smartboard.gemini_ocr', level='WARNING') as logs:
                    with self.assertRaisesRegex(RuntimeError, 'empty response'):
                        ocr_service.run_gemini_ocr(self.image_path)

        self.assertEqual(json.loads(logs.records[0].getMessage())['outcome'], 'empty_response')
        self.assertEqual(client_factory.call_count, 1)

    def test_transient_failures_are_retried_three_times_with_bounded_backoff(self):
        failure = _api_error(503, 'UNAVAILABLE')
        with patch('google.genai.Client') as client_factory:
            client = self._client(
                client_factory,
                side_effect=[failure, failure, failure],
            )
            with patch.dict(os.environ, {
                'GEMINI_API_KEY': 'test-key-not-a-real-credential',
                'GEMINI_OCR_MODEL': 'gemini-3.1-flash-lite',
                'GEMINI_OCR_TIMEOUT_MS': '45000',
            }):
                with patch.object(ocr_service.time, 'sleep') as sleep:
                    with patch.object(ocr_service.random, 'uniform', return_value=0.1):
                        with self.assertLogs(
                            'smartboard.gemini_ocr', level='WARNING'
                        ) as logs:
                            with self.assertRaisesRegex(
                                RuntimeError, 'after 3 attempt'
                            ):
                                ocr_service.run_gemini_ocr(self.image_path)

        self.assertEqual(client.models.generate_content.call_count, 3)
        self.assertEqual(client_factory.call_count, 3)
        self.assertEqual(sleep.call_count, 2)
        self.assertAlmostEqual(sleep.call_args_list[0].args[0], 1.1)
        self.assertAlmostEqual(sleep.call_args_list[1].args[0], 2.1)
        self.assertTrue(all(
            call.kwargs['http_options'].retry_options.attempts == 1
            for call in client_factory.call_args_list
        ))
        records = [json.loads(record.getMessage()) for record in logs.records]
        self.assertEqual([record['attempt'] for record in records], [1, 2, 3])
        self.assertEqual(records[0]['outcome'], 'retry_scheduled')
        self.assertEqual(records[0]['error_code'], 503)
        self.assertEqual(records[0]['http_status'], 503)
        self.assertEqual(records[-1]['outcome'], 'failed')

    def test_only_structured_per_minute_429_errors_are_retryable(self):
        per_minute_error = _api_error(
            429, 'RESOURCE_EXHAUSTED', details=_per_minute_quota()
        )
        daily_quota_error = _api_error(
            429,
            'RESOURCE_EXHAUSTED',
            details=[{
                '@type': 'type.googleapis.com/google.rpc.QuotaFailure',
                'violations': [{
                    'quotaId': 'GenerateRequestsPerDayPerProject',
                    'description': 'Daily request limit exceeded.',
                }],
            }],
        )
        unknown_quota_error = _api_error(429, 'RESOURCE_EXHAUSTED')

        self.assertTrue(ocr_service._is_retryable_gemini_error(per_minute_error))
        self.assertFalse(ocr_service._is_retryable_gemini_error(daily_quota_error))
        self.assertFalse(ocr_service._is_retryable_gemini_error(unknown_quota_error))
        self.assertTrue(ocr_service._is_retryable_gemini_error(
            _api_error(503, 'UNAVAILABLE')
        ))
        for code, status in (
            (400, 'INVALID_ARGUMENT'),
            (401, 'UNAUTHENTICATED'),
            (403, 'PERMISSION_DENIED'),
            (404, 'NOT_FOUND'),
        ):
            self.assertFalse(ocr_service._is_retryable_gemini_error(
                _api_error(code, status)
            ))
        self.assertTrue(ocr_service._is_retryable_gemini_error(
            httpx.ReadTimeout('request timed out')
        ))
        self.assertTrue(ocr_service._is_retryable_gemini_error(
            httpx.ConnectError('network unavailable')
        ))

    def test_retry_after_is_capped_and_backoff_has_small_jitter(self):
        rate_limit = _api_error(
            429,
            'RESOURCE_EXHAUSTED',
            details=_per_minute_quota(),
            headers={'Retry-After': '600'},
        )
        with patch.object(ocr_service.random, 'uniform', return_value=0.2):
            self.assertEqual(
                ocr_service._retry_delay(1, rate_limit, 120), 30
            )
            self.assertAlmostEqual(
                ocr_service._retry_delay(1, RuntimeError(), 120), 1.2
            )
            self.assertAlmostEqual(
                ocr_service._retry_delay(2, RuntimeError(), 120), 2.2
            )
            self.assertAlmostEqual(
                ocr_service._retry_delay(1, RuntimeError(), 0.5), 0.5
            )

    def test_deadline_prevents_retry_when_backoff_cannot_fit(self):
        now = [0.0]
        client = MagicMock()
        client.__enter__.return_value = client

        def timeout_request(**kwargs):
            now[0] = 1.7
            raise httpx.ReadTimeout('slow request')

        client.models.generate_content.side_effect = timeout_request
        with patch('google.genai.Client', return_value=client) as client_factory:
            with patch.dict(os.environ, {
                'GEMINI_API_KEY': 'test-key-not-a-real-credential',
                'GEMINI_OCR_MODEL': 'gemini-3.1-flash-lite',
            }):
                with patch.object(
                    ocr_service, 'GEMINI_OVERALL_DEADLINE_SECONDS', 2
                ):
                    with patch.object(
                        ocr_service.time, 'monotonic',
                        side_effect=lambda: now[0],
                    ):
                        with patch.object(ocr_service.time, 'sleep') as sleep:
                            with patch.object(
                                ocr_service.random, 'uniform', return_value=0
                            ):
                                with self.assertRaisesRegex(
                                    RuntimeError, 'overall deadline'
                                ):
                                    ocr_service.run_gemini_ocr(self.image_path)

        self.assertEqual(client_factory.call_count, 1)
        self.assertEqual(client.models.generate_content.call_count, 1)
        sleep.assert_not_called()

    def test_logging_failure_does_not_fail_ocr(self):
        with patch('google.genai.Client') as client_factory:
            self._client(client_factory, response=_response())
            with patch.dict(os.environ, {
                'GEMINI_API_KEY': 'test-key-not-a-real-credential',
                'GEMINI_OCR_MODEL': 'gemini-3.1-flash-lite',
            }):
                with patch.object(
                    ocr_service.gemini_attempt_logger,
                    'log',
                    side_effect=OSError('private sink details'),
                ):
                    fallback_stderr = io.StringIO()
                    with contextlib.redirect_stderr(fallback_stderr):
                        result = ocr_service.run_gemini_ocr(self.image_path)

        self.assertEqual(result['text'], 'Recognized text')
        self.assertIn('OSError', fallback_stderr.getvalue())
        self.assertNotIn('private sink details', fallback_stderr.getvalue())

    def test_attempt_logs_route_to_stderr_without_propagation(self):
        handler = settings.LOGGING['handlers']['gemini_ocr_console']
        logger = settings.LOGGING['loggers']['smartboard.gemini_ocr']
        self.assertEqual(handler['class'], 'logging.StreamHandler')
        self.assertEqual(handler['stream'], 'ext://sys.stderr')
        self.assertEqual(logger['handlers'], ['gemini_ocr_console'])
        self.assertFalse(logger['propagate'])


class GeminiOCRViewTests(TestCase):
    def setUp(self):
        self.media_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.media_dir.cleanup)
        media_settings = override_settings(MEDIA_ROOT=self.media_dir.name)
        media_settings.enable()
        self.addCleanup(media_settings.disable)

        user_model = get_user_model()
        self.teacher = user_model.objects.create_user(
            username='gemini-ocr-teacher',
            password='test-password-123',
        )
        TeacherProfile.objects.create(
            user=self.teacher,
            approval_status='approved',
        )
        course = Course.objects.create(code='GEMINI101', name='OCR Test Course')
        session = LessonSession.objects.create(
            course=course,
            title='OCR Review',
            date=timezone.now().date(),
            owner=self.teacher,
        )
        self.capture = Capture.objects.create(
            session=session,
            image=SimpleUploadedFile(
                'board.jpg', b'mocked image bytes', content_type='image/jpeg'
            ),
            original_extracted_text='Original OCR result',
            extracted_text='Teacher correction',
        )
        self.client = APIClient()
        self.client.force_login(self.teacher)

    def test_manual_gemini_ocr_does_not_overwrite_teacher_text_by_default(self):
        with patch(
            'apps.core.views.run_gemini_ocr',
            return_value={
                'text': 'New OCR result',
                'engine': 'gemini',
                'model': 'gemini-3.1-flash-lite',
            },
        ) as run_ocr:
            response = self.client.post(
                '/api/captures/%s/ocr/?engine=gemini&source=original&save=0'
                % self.capture.pk
            )

        self.assertEqual(response.status_code, 200)
        run_ocr.assert_called_once_with(
            self.capture.image.path,
            capture_id=self.capture.pk,
        )
        self.capture.refresh_from_db()
        self.assertEqual(self.capture.original_extracted_text, 'Original OCR result')
        self.assertEqual(self.capture.extracted_text, 'Teacher correction')

    def test_gemini_failure_does_not_log_or_return_api_key(self):
        secret = 'test-key-not-a-real-credential'
        with patch.dict(os.environ, {'GEMINI_API_KEY': secret}):
            with patch(
                'apps.core.views.run_gemini_ocr',
                side_effect=RuntimeError('request failed with ' + secret),
            ):
                with self.assertLogs('apps.core.views', level='ERROR') as logs:
                    response = self.client.post(
                        '/api/captures/%s/ocr/?engine=gemini&source=original'
                        % self.capture.pk
                    )

        self.assertEqual(response.status_code, 502)
        self.assertNotIn(secret, response.data['detail'])
        self.assertNotIn(secret, logs.records[0].getMessage())
        self.capture.refresh_from_db()
        self.assertNotIn(secret, self.capture.error_message)
        self.assertEqual(self.capture.extracted_text, 'Teacher correction')
