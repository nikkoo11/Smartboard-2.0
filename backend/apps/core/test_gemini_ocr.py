import base64
import contextlib
import datetime
import io
import json
import os
import tempfile
import traceback
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

import httpx
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from google.genai.errors import APIError
from rest_framework.test import APIClient

from apps.core import ocr_service
from apps.core.models import (
    Capture,
    Course,
    LessonSession,
    ProcessingTask,
    StudentProfile,
    TeacherProfile,
)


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


def _api_error(code, status, details=None, headers=None, message=None):
    body = {
        'error': {
            'code': code,
            'status': status,
            'details': details or [],
        },
    }
    if message is not None:
        body['error']['message'] = message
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

    def test_sanitizer_redacts_credentials_urls_binary_data_and_truncates(self):
        api_key = 'AIza' + ('A' * 35)
        bearer_token = 'bearer-fake-token-123'
        device_token = 'device-shared-fake-456'
        image_base64 = base64.b64encode(b'fake image bytes').decode('ascii')
        raw_message = (
            'api_key=%s; Authorization: Bearer %s; device_token=%s; '
            'https://example.invalid/ocr?key=%s&access_token=%s; '
            'data:image/png;base64,%s; %s'
        ) % (
            api_key,
            bearer_token,
            device_token,
            api_key,
            bearer_token,
            image_base64,
            'x' * 300,
        )

        with patch.dict(os.environ, {
            'GEMINI_API_KEY': api_key,
            'DEVICE_TOKEN': device_token,
        }):
            sanitized = ocr_service._sanitize_error(
                raw_message, key=api_key, max_length=200
            )

        for secret in (api_key, bearer_token, device_token, image_base64):
            self.assertNotIn(secret, sanitized)
        self.assertIn('[URL REDACTED]', sanitized)
        self.assertLessEqual(len(sanitized), 200)
        self.assertEqual(
            ocr_service._truncate_diagnostic_message('x' * 250),
            'x' * 200,
        )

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
        self.assertTrue(all(record['max_attempts'] == 3 for record in records))
        self.assertEqual(records[0]['outcome'], 'retry_scheduled')
        self.assertEqual(records[0]['http_status'], 503)
        self.assertEqual(records[0]['exception_class'], 'APIError')
        self.assertEqual(records[0]['error_status'], 'UNAVAILABLE')
        self.assertTrue(records[0]['retryable'])
        self.assertEqual(records[0]['retry_reason'], 'transient_http_status')
        self.assertEqual(records[0]['retry_delay_ms'], 1100)
        self.assertIsNone(records[-1]['retry_delay_ms'])
        self.assertGreaterEqual(records[0]['duration_ms'], 0)
        timestamp = datetime.datetime.fromisoformat(records[0]['timestamp'])
        self.assertEqual(timestamp.utcoffset(), datetime.timedelta(0))
        self.assertLessEqual(len(records[0]['error_message']), 200)
        self.assertNotIn('error_code', records[0])
        self.assertEqual(records[-1]['outcome'], 'failed')

    def test_failure_logs_safe_diagnostics_without_exception_payload(self):
        api_key = 'AIza' + ('B' * 35)
        bearer_token = 'fake-bearer-secret-789'
        device_token = 'fake-device-shared-token-012'
        prompt = 'PRIVATE_PROMPT_TEXT_9f3a'
        ocr_text = 'PRIVATE_OCR_TEXT_4c8b'
        response_body_text = 'PRIVATE_RESPONSE_BODY_7d2e'
        image_base64 = base64.b64encode(b'private fake image').decode('ascii')
        unsafe_message = (
            'Authorization: Bearer %s; device_token=%s; '
            'https://example.invalid/path?key=%s; '
            'data:image/png;base64,%s; %s; %s; %s'
        ) % (
            bearer_token,
            device_token,
            api_key,
            image_base64,
            prompt,
            ocr_text,
            response_body_text,
        )
        failure = _api_error(
            400,
            'INVALID_ARGUMENT',
            details=[{
                'body': unsafe_message,
                'image_bytes': b'private image bytes',
            }],
            message=unsafe_message,
        )

        with patch('google.genai.Client') as client_factory:
            self._client(client_factory, side_effect=failure)
            with patch.dict(os.environ, {
                'GEMINI_API_KEY': api_key,
                'GEMINI_OCR_MODEL': 'gemini-3.1-flash-lite',
                'DEVICE_TOKEN': device_token,
            }):
                with self.assertLogs(
                    'smartboard.gemini_ocr', level='WARNING'
                ) as logs:
                    with self.assertRaises(RuntimeError) as raised:
                        ocr_service.run_gemini_ocr(self.image_path)

        error = raised.exception
        self.assertEqual(
            str(error),
            'Gemini OCR request failed (INVALID_ARGUMENT) after 1 attempt(s).',
        )
        self.assertIsNone(error.__cause__)
        self.assertIsNone(error.__context__)

        record = json.loads(logs.records[0].getMessage())
        self.assertEqual(record['http_status'], 400)
        self.assertEqual(record['error_status'], 'INVALID_ARGUMENT')
        self.assertEqual(record['exception_class'], 'APIError')
        self.assertEqual(
            record['error_message'],
            'Provider error details were omitted for safety.',
        )
        self.assertEqual(record['attempt'], 1)
        self.assertEqual(record['max_attempts'], 3)
        self.assertFalse(record['retryable'])
        self.assertEqual(record['retry_reason'], 'not_retryable')
        self.assertIsNone(record['retry_delay_ms'])
        self.assertIn('timestamp', record)
        self.assertIn('duration_ms', record)
        self.assertNotIn('error_code', record)
        self.assertNotIn('error_class', record)

        diagnostic_output = (
            logs.records[0].getMessage()
            + repr(error)
            + ''.join(traceback.format_exception(error))
        )
        for sensitive_value in (
            api_key,
            bearer_token,
            device_token,
            image_base64,
            prompt,
            ocr_text,
            response_body_text,
            'private image bytes',
            unsafe_message,
        ):
            self.assertNotIn(sensitive_value, diagnostic_output)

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
        self.course = Course.objects.create(
            code='GEMINI101', name='OCR Test Course'
        )
        self.session = LessonSession.objects.create(
            course=self.course,
            title='OCR Review',
            date=timezone.now().date(),
            owner=self.teacher,
        )
        self.capture = Capture.objects.create(
            session=self.session,
            image=SimpleUploadedFile(
                'board.jpg', b'mocked image bytes', content_type='image/jpeg'
            ),
            original_extracted_text='Original OCR result',
            extracted_text='Teacher correction',
        )
        self.client = APIClient()
        self.client.force_login(self.teacher)

    def _create_teacher(self, username, approval_status='approved'):
        user = get_user_model().objects.create_user(
            username=username,
            password='test-password-123',
        )
        TeacherProfile.objects.create(
            user=user,
            approval_status=approval_status,
        )
        return user

    def _create_capture_for(self, owner, suffix):
        session = LessonSession.objects.create(
            course=self.course,
            title='OCR Retry %s' % suffix,
            date=timezone.now().date(),
            owner=owner,
        )
        return Capture.objects.create(
            session=session,
            image=SimpleUploadedFile(
                'board-%s.jpg' % suffix,
                b'mocked image bytes',
                content_type='image/jpeg',
            ),
            status='failed',
            ocr_engine='gemini',
            error_message='Previous sanitized failure',
        )

    def _failed_capture(self, capture=None):
        capture = capture or self.capture
        capture.status = 'failed'
        capture.ocr_engine = 'gemini'
        capture.error_message = 'Previous sanitized failure'
        capture.processed_at = None
        capture.save(update_fields=[
            'status', 'ocr_engine', 'error_message', 'processed_at',
        ])
        return capture

    def _retry_gemini_url(self, capture=None):
        capture = capture or self.capture
        return '/api/captures/%s/retry-gemini/' % capture.pk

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

    def test_retry_gemini_denies_anonymous_user(self):
        with patch('apps.core.views.run_gemini_ocr') as run_gemini:
            response = APIClient().post(self._retry_gemini_url())

        self.assertEqual(response.status_code, 403)
        run_gemini.assert_not_called()

    def test_retry_gemini_denies_student_and_unapproved_teacher(self):
        student = get_user_model().objects.create_user(
            username='gemini-retry-student',
            password='test-password-123',
        )
        StudentProfile.objects.create(
            user=student,
            student_id='GEMINI-RETRY-001',
            year_level='1st Year',
            section='A',
            course=self.course,
        )
        pending_teacher = self._create_teacher(
            'gemini-retry-pending-teacher',
            approval_status='pending',
        )

        with patch('apps.core.views.run_gemini_ocr') as run_gemini:
            for role, user in (
                ('student', student),
                ('unapproved teacher', pending_teacher),
            ):
                with self.subTest(role=role):
                    self.client.force_authenticate(user)
                    response = self.client.post(self._retry_gemini_url())
                    self.assertEqual(response.status_code, 403)

        run_gemini.assert_not_called()

    def test_retry_gemini_allows_capture_owner_and_admin(self):
        capture = self._failed_capture()
        result = {
            'text': 'New OCR result',
            'engine': 'gemini',
            'model': 'gemini-3.1-flash-lite',
        }
        admin = get_user_model().objects.create_superuser(
            username='gemini-retry-admin',
            password='test-password-123',
        )

        with patch(
            'apps.core.views.run_gemini_ocr',
            return_value=result,
        ) as run_ocr:
            for role, user in (
                ('approved owner', self.teacher),
                ('admin', admin),
            ):
                with self.subTest(role=role):
                    self._failed_capture(capture)
                    self.client.force_authenticate(user)
                    response = self.client.post(self._retry_gemini_url(capture))
                    self.assertEqual(response.status_code, 200)
                    expected_call_count = 1 if role == 'approved owner' else 2
                    self.assertEqual(run_ocr.call_count, expected_call_count)

    def test_retry_gemini_hides_capture_from_another_teacher(self):
        other_teacher = self._create_teacher('gemini-retry-other-teacher')
        capture = self._create_capture_for(other_teacher, 'other')
        result = {
            'text': 'New OCR result',
            'engine': 'gemini',
            'model': 'gemini-3.1-flash-lite',
        }

        with patch(
            'apps.core.views.run_gemini_ocr',
            return_value=result,
        ) as run_ocr:
            with self.subTest(role='capture owner'):
                self.client.force_authenticate(other_teacher)
                owner_response = self.client.post(self._retry_gemini_url(capture))
                self.assertEqual(owner_response.status_code, 200)
                run_ocr.assert_called_once()

            with self.subTest(role='another teacher'):
                self._failed_capture(capture)
                self.client.force_authenticate(self.teacher)
                response = self.client.post(self._retry_gemini_url(capture))
                self.assertEqual(response.status_code, 404)
                run_ocr.assert_called_once()

    def test_retry_gemini_rejects_non_failed_capture_states(self):
        with patch('apps.core.views.run_gemini_ocr') as run_ocr:
            for capture_status in ('processing', 'queued', 'done'):
                with self.subTest(capture_status=capture_status):
                    self.capture.status = capture_status
                    self.capture.save(update_fields=['status'])
                    response = self.client.post(self._retry_gemini_url())
                    self.assertEqual(response.status_code, 409)

        run_ocr.assert_not_called()

    def test_retry_gemini_returns_conflict_if_atomic_claim_fails(self):
        capture = self._failed_capture()
        manager_filter = Capture.objects.filter
        claim_update = Mock(return_value=0)

        def filter_with_lost_claim(*args, **kwargs):
            if (
                kwargs.get('pk') == capture.pk
                and kwargs.get('status') == 'failed'
            ):
                return SimpleNamespace(update=claim_update)
            return manager_filter(*args, **kwargs)

        with patch.object(
            Capture.objects,
            'filter',
            side_effect=filter_with_lost_claim,
        ), patch('apps.core.views.run_gemini_ocr') as run_ocr:
            response = self.client.post(self._retry_gemini_url(capture))

        self.assertEqual(response.status_code, 409)
        claim_update.assert_called_once()
        self.assertEqual(
            claim_update.call_args.kwargs.get('status'),
            'processing',
        )
        run_ocr.assert_not_called()

    def test_retry_gemini_success_preserves_teacher_text_and_has_no_side_effects(self):
        capture = self._failed_capture()
        session = capture.session
        session.processing_status = 'awaiting_review'
        session.save(update_fields=['processing_status'])
        task_count = ProcessingTask.objects.filter(session=session).count()
        result = {
            'text': 'New OCR result',
            'engine': 'gemini',
            'model': 'gemini-3.1-flash-lite',
        }
        observed_capture_statuses = []

        def run_gemini_after_claim(image_path, capture_id):
            observed_capture_statuses.append(
                Capture.objects.get(pk=capture_id).status
            )
            return result

        with patch(
            'apps.core.views.run_gemini_ocr',
            side_effect=run_gemini_after_claim,
        ) as run_gemini, patch('apps.core.views.run_ocr') as run_tesseract:
            response = self.client.post(self._retry_gemini_url(capture))

        with self.subTest(assertion='successful response'):
            self.assertEqual(response.status_code, 200)
        with self.subTest(assertion='Gemini call arguments'):
            run_gemini.assert_called_once_with(
                capture.image.path,
                capture_id=capture.pk,
            )
        with self.subTest(assertion='claim precedes Gemini call'):
            self.assertEqual(observed_capture_statuses, ['processing'])
        run_tesseract.assert_not_called()
        if response.status_code == 200:
            self.assertFalse(response.data['saved'])
        capture.refresh_from_db()
        with self.subTest(assertion='successful capture state'):
            self.assertEqual(capture.status, 'done')
            self.assertEqual(capture.ocr_engine, 'gemini')
            self.assertEqual(capture.error_message, '')
            self.assertIsNotNone(capture.processed_at)
            self.assertEqual(capture.extracted_text, 'Teacher correction')
            self.assertEqual(capture.original_extracted_text, 'Original OCR result')
        session.refresh_from_db()
        self.assertEqual(session.processing_status, 'awaiting_review')
        self.assertEqual(
            ProcessingTask.objects.filter(session=session).count(),
            task_count,
        )

    def test_retry_gemini_failure_persists_only_sanitized_error(self):
        capture = self._failed_capture()
        capture.error_message = ''
        capture.save(update_fields=['error_message'])
        session = capture.session
        session.processing_status = 'awaiting_review'
        session.save(update_fields=['processing_status'])
        task_count = ProcessingTask.objects.filter(session=session).count()
        secret = 'retry-test-secret-not-a-real-credential'
        provider_text = 'PRIVATE_PROVIDER_BODY: ' + secret

        with patch.dict(os.environ, {'GEMINI_API_KEY': secret}):
            with patch(
                'apps.core.views.run_gemini_ocr',
                side_effect=RuntimeError(provider_text),
            ) as run_gemini, patch('apps.core.views.run_ocr') as run_tesseract:
                response = self.client.post(self._retry_gemini_url(capture))

        with self.subTest(assertion='502 response'):
            self.assertEqual(response.status_code, 502)
        if response.status_code == 502:
            detail = response.data['detail']
        else:
            detail = response.content.decode()
        with self.subTest(assertion='Gemini call'):
            run_gemini.assert_called_once()
        with self.subTest(assertion='sanitized HTTP detail'):
            self.assertTrue(detail.startswith('Gemini OCR failed: '))
            self.assertNotIn(secret, detail)
            self.assertNotIn('PRIVATE_PROVIDER_BODY', detail)

        capture.refresh_from_db()
        with self.subTest(assertion='failed capture and sanitized stored error'):
            self.assertEqual(capture.status, 'failed')
            stored_error = capture.error_message
            self.assertTrue(stored_error)
            self.assertLessEqual(len(stored_error), 500)
            self.assertNotIn(secret, stored_error)
            self.assertNotIn('PRIVATE_PROVIDER_BODY', stored_error)
        with self.subTest(assertion='failure side effects'):
            session.refresh_from_db()
            self.assertEqual(session.processing_status, 'awaiting_review')
            self.assertEqual(
                ProcessingTask.objects.filter(session=session).count(),
                task_count,
            )
            run_tesseract.assert_not_called()
