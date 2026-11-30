"""Device API rate limiting tests (Stage 4E-2).

Run:
    python manage.py test apps.core.test_throttling -v 1 --keepdb
"""
from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APIClient, APITestCase
from django.contrib.auth import get_user_model

User = get_user_model()
DEVICE_TOKEN = 'test-device-token-123'


@override_settings(DEVICE_TOKEN=DEVICE_TOKEN)
class DeviceThrottleTests(APITestCase):
    """Rate limiting for ESP32 device API endpoints."""

    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.valid_headers = {'HTTP_AUTHORIZATION': f'Token {DEVICE_TOKEN}'}
        self.invalid_headers = {'HTTP_AUTHORIZATION': 'Token invalid-token'}

    def tearDown(self):
        cache.clear()

    # --- device/status/ (60/min) ---

    def test_status_below_limit_succeeds(self):
        response = self.client.get('/api/device/status/', **self.valid_headers)
        self.assertEqual(response.status_code, 200)

    def test_status_exceeds_limit_returns_429(self):
        for _ in range(60):
            self.client.get('/api/device/status/', **self.valid_headers)
        response = self.client.get('/api/device/status/', **self.valid_headers)
        self.assertEqual(response.status_code, 429)

    def test_status_invalid_token_throttled_before_auth(self):
        # Exhaust limit with valid token
        for _ in range(60):
            self.client.get('/api/device/status/', **self.valid_headers)
        # Invalid token should return 429 (throttled), not 401
        response = self.client.get('/api/device/status/', **self.invalid_headers)
        self.assertEqual(response.status_code, 429)

    def test_status_no_token_throttled(self):
        for _ in range(60):
            self.client.get('/api/device/status/')
        response = self.client.get('/api/device/status/')
        self.assertEqual(response.status_code, 429)

    def test_status_retry_after_header(self):
        for _ in range(60):
            self.client.get('/api/device/status/', **self.valid_headers)
        response = self.client.get('/api/device/status/', **self.valid_headers)
        self.assertEqual(response.status_code, 429)
        self.assertIn('Retry-After', response)

    # --- device/processing-status/ (60/min) ---

    def test_processing_status_below_limit_succeeds(self):
        response = self.client.get(
            '/api/device/processing-status/', **self.valid_headers
        )
        self.assertEqual(response.status_code, 200)

    def test_processing_status_exceeds_limit_returns_429(self):
        for _ in range(60):
            self.client.get('/api/device/processing-status/', **self.valid_headers)
        response = self.client.get(
            '/api/device/processing-status/', **self.valid_headers
        )
        self.assertEqual(response.status_code, 429)

    # --- device/capture-request/ (10/min) ---

    def test_capture_request_below_limit_succeeds(self):
        response = self.client.post(
            '/api/device/capture-request/', **self.valid_headers
        )
        self.assertIn(response.status_code, (200, 201, 409))

    def test_capture_request_exceeds_limit_returns_429(self):
        for _ in range(10):
            self.client.post('/api/device/capture-request/', **self.valid_headers)
        response = self.client.post(
            '/api/device/capture-request/', **self.valid_headers
        )
        self.assertEqual(response.status_code, 429)

    def test_capture_request_invalid_token_throttled_before_auth(self):
        for _ in range(10):
            self.client.post('/api/device/capture-request/', **self.valid_headers)
        response = self.client.post(
            '/api/device/capture-request/', **self.invalid_headers
        )
        self.assertEqual(response.status_code, 429)

    # --- device/end-session/ (5/min) ---

    def test_end_session_below_limit_succeeds(self):
        response = self.client.post(
            '/api/device/end-session/', **self.valid_headers
        )
        self.assertIn(response.status_code, (200, 409))

    def test_end_session_exceeds_limit_returns_429(self):
        for _ in range(5):
            self.client.post('/api/device/end-session/', **self.valid_headers)
        response = self.client.post(
            '/api/device/end-session/', **self.valid_headers
        )
        self.assertEqual(response.status_code, 429)

    # --- device/finalize/ (5/min) ---

    def test_finalize_below_limit_succeeds(self):
        response = self.client.post(
            '/api/device/finalize/', **self.valid_headers
        )
        self.assertIn(response.status_code, (200, 201, 409))

    def test_finalize_exceeds_limit_returns_429(self):
        for _ in range(5):
            self.client.post('/api/device/finalize/', **self.valid_headers)
        response = self.client.post('/api/device/finalize/', **self.valid_headers)
        self.assertEqual(response.status_code, 429)

    # --- device/retry-processing/ (5/min) ---

    def test_retry_below_limit_succeeds(self):
        response = self.client.post(
            '/api/device/retry-processing/', **self.valid_headers
        )
        self.assertIn(response.status_code, (200, 409))

    def test_retry_exceeds_limit_returns_429(self):
        for _ in range(5):
            self.client.post(
                '/api/device/retry-processing/', **self.valid_headers
            )
        response = self.client.post(
            '/api/device/retry-processing/', **self.valid_headers
        )
        self.assertEqual(response.status_code, 429)

    # --- device/info/ (10/min, authenticated) ---

    def test_info_below_limit_succeeds(self):
        from apps.core.models import TeacherProfile
        teacher = User.objects.create_user('info_user', password='pw-test-123')
        TeacherProfile.objects.create(user=teacher, approval_status='approved')
        self.client.force_authenticate(teacher)
        response = self.client.get('/api/device/info/')
        self.assertEqual(response.status_code, 200)

    def test_info_exceeds_limit_returns_429(self):
        from apps.core.models import TeacherProfile
        teacher = User.objects.create_user('info_user2', password='pw-test-123')
        TeacherProfile.objects.create(user=teacher, approval_status='approved')
        self.client.force_authenticate(teacher)
        for _ in range(10):
            self.client.get('/api/device/info/')
        response = self.client.get('/api/device/info/')
        self.assertEqual(response.status_code, 429)

    # --- device/capture/ (30/min, unused by firmware but throttled) ---

    def test_capture_upload_exceeds_limit_returns_429(self):
        for _ in range(30):
            self.client.post('/api/device/capture/', **self.valid_headers)
        response = self.client.post('/api/device/capture/', **self.valid_headers)
        self.assertEqual(response.status_code, 429)

    # --- scope isolation ---

    def test_scopes_do_not_share_buckets(self):
        # Exhaust device_status limit (60/min)
        for _ in range(60):
            self.client.get('/api/device/status/', **self.valid_headers)
        # device_processing_status should still work (independent scope)
        response = self.client.get(
            '/api/device/processing-status/', **self.valid_headers
        )
        self.assertEqual(response.status_code, 200)
        # device_status should still be throttled
        response = self.client.get('/api/device/status/', **self.valid_headers)
        self.assertEqual(response.status_code, 429)

    # --- existing authenticated endpoints unaffected ---

    def test_teacher_endpoints_unaffected_by_device_throttle(self):
        user = User.objects.create_user('teacher_x', password='pw-test-123')
        self.client.force_authenticate(user)
        # Device throttling should not touch authenticated teacher endpoints
        response = self.client.get('/api/sessions/')
        self.assertEqual(response.status_code, 200)


# --- DeviceInfo permission tests (Stage 4E-3) ---


@override_settings(DEVICE_TOKEN=DEVICE_TOKEN)
class DeviceInfoPermissionTests(APITestCase):
    """Permission matrix for /api/device/info/ (Stage 4E-3)."""

    def setUp(self):
        cache.clear()
        self.client = APIClient()

    def tearDown(self):
        cache.clear()

    def test_anonymous_denied(self):
        response = self.client.get('/api/device/info/')
        self.assertEqual(response.status_code, 403)

    def test_admin_allowed(self):
        admin = User.objects.create_superuser('admin_dev', password='pw-test-123')
        self.client.force_authenticate(admin)
        response = self.client.get('/api/device/info/')
        self.assertEqual(response.status_code, 200)

    def test_approved_teacher_allowed(self):
        teacher = User.objects.create_user('teacher_dev', password='pw-test-123')
        from apps.core.models import TeacherProfile
        TeacherProfile.objects.create(user=teacher, approval_status='approved')
        self.client.force_authenticate(teacher)
        response = self.client.get('/api/device/info/')
        self.assertEqual(response.status_code, 200)

    def test_student_denied(self):
        student = User.objects.create_user('student_dev', password='pw-test-123')
        from apps.core.models import StudentProfile
        StudentProfile.objects.create(
            user=student, student_id='SD-DEV',
            year_level='1st Year', section='X'
        )
        self.client.force_authenticate(student)
        response = self.client.get('/api/device/info/')
        self.assertEqual(response.status_code, 403)

    def test_pending_teacher_denied(self):
        teacher = User.objects.create_user('teacher_pending_dev', password='pw-test-123')
        from apps.core.models import TeacherProfile
        TeacherProfile.objects.create(user=teacher, approval_status='pending')
        self.client.force_authenticate(teacher)
        response = self.client.get('/api/device/info/')
        self.assertEqual(response.status_code, 403)

    def test_rejected_teacher_denied(self):
        teacher = User.objects.create_user('teacher_rejected_dev', password='pw-test-123')
        from apps.core.models import TeacherProfile
        TeacherProfile.objects.create(user=teacher, approval_status='rejected')
        self.client.force_authenticate(teacher)
        response = self.client.get('/api/device/info/')
        self.assertEqual(response.status_code, 403)

    def test_response_format_unchanged(self):
        admin = User.objects.create_superuser('admin_dev2', password='pw-test-123')
        self.client.force_authenticate(admin)
        response = self.client.get('/api/device/info/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn('device_last_seen', data)
        self.assertIn('device_online', data)

    def test_device_info_throttle_still_active(self):
        teacher = User.objects.create_user('teacher_dev2', password='pw-test-123')
        from apps.core.models import TeacherProfile
        TeacherProfile.objects.create(user=teacher, approval_status='approved')
        self.client.force_authenticate(teacher)
        for _ in range(10):
            self.client.get('/api/device/info/')
        response = self.client.get('/api/device/info/')
        self.assertEqual(response.status_code, 429)

    def test_other_device_endpoints_unaffected(self):
        # device_status still requires device token + throttle, not user auth
        teacher = User.objects.create_user('teacher_dev3', password='pw-test-123')
        self.client.force_authenticate(teacher)
        # Without device token, device_status should fail (401), not succeed via user auth
        response = self.client.get('/api/device/status/')
        self.assertEqual(response.status_code, 401)

