"""Tests for student self-registration API (Stage 4C-4).

Run:
    python manage.py test apps.core.test_student_registration --noinput
"""
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.core.models import StudentProfile

User = get_user_model()

STRONG = 'Classroom-Pass-2026!'
WEAK = 'abc'


def items(response):
    data = response.json()
    return data['results'] if isinstance(data, dict) and 'results' in data else data


class StudentRegistrationTests(TestCase):
    """Student self-registration endpoint behavior."""

    def setUp(self):
        self.client = APIClient()
        cache.clear()

    def tearDown(self):
        cache.clear()

    def _register_payload(self, **overrides):
        payload = {
            'first_name': 'Ana',
            'last_name': 'Cruz',
            'email': 'ana.cruz@example.com',
            'password': STRONG,
            'confirm_password': STRONG,
        }
        payload.update(overrides)
        return payload

    def _register(self, **overrides):
        return self.client.post(
            '/api/auth/register/student/',
            self._register_payload(**overrides),
            format='json',
        )

    # ---- successful registration -------------------------------------------
    def test_successful_student_registration(self):
        response = self._register()
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data['display_name'], 'Ana Cruz')
        self.assertEqual(data['email'], 'ana.cruz@example.com')
        self.assertEqual(data['role'], 'student')
        self.assertNotIn('password', data)

        user = User.objects.get(email='ana.cruz@example.com')
        self.assertEqual(user.first_name, 'Ana')
        self.assertEqual(user.last_name, 'Cruz')
        self.assertFalse(user.is_superuser)
        self.assertFalse(user.is_staff)

        profile = StudentProfile.objects.get(user=user)
        self.assertIsNone(profile.student_id)
        self.assertEqual(profile.program, '')
        self.assertEqual(profile.year_level, '')
        self.assertEqual(profile.section, '')

    def test_multi_word_first_name(self):
        """'Mary Ann' as first_name should be preserved as-is."""
        response = self._register(first_name='Mary Ann', last_name='Smith', email='mary.ann@example.com')
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(email='mary.ann@example.com')
        self.assertEqual(user.first_name, 'Mary Ann')
        self.assertEqual(user.last_name, 'Smith')

    def test_multi_word_last_name(self):
        """'De la Cruz' as last_name should be preserved as-is."""
        response = self._register(first_name='Maria', last_name='De la Cruz', email='maria.delacruz@example.com')
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(email='maria.delacruz@example.com')
        self.assertEqual(user.first_name, 'Maria')
        self.assertEqual(user.last_name, 'De la Cruz')

    def test_full_name_fallback(self):
        """When only full_name is provided, it is split into first/last name."""
        response = self._register(full_name='Maria Santos', first_name='', last_name='', email='maria.santos@example.com')
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(email='maria.santos@example.com')
        self.assertEqual(user.first_name, 'Maria')
        self.assertEqual(user.last_name, 'Santos')

    def test_email_saved(self):
        response = self._register(email='unique.student@example.edu')
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(email='unique.student@example.edu')
        self.assertEqual(user.email, 'unique.student@example.edu')

    def test_student_profile_created(self):
        self._register()
        user = User.objects.get(email='ana.cruz@example.com')
        self.assertTrue(hasattr(user, 'student_profile'))
        self.assertIsNone(user.student_profile.student_id)

    def test_student_role_returned(self):
        response = self._register()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['role'], 'student')

    def test_program_year_level_section_initially_empty(self):
        response = self._register()
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(email='ana.cruz@example.com')
        profile = user.student_profile
        self.assertEqual(profile.program, '')
        self.assertEqual(profile.year_level, '')
        self.assertEqual(profile.section, '')

    # ---- rejection cases -----------------------------------------------------
    def test_duplicate_email_rejected(self):
        self._register()
        response = self._register(email='ana.cruz@example.com')
        self.assertEqual(response.status_code, 400)

    def test_missing_required_fields_rejected(self):
        response = self.client.post(
            '/api/auth/register/student/',
            {'email': 'ana.cruz@example.com'},
            format='json',
        )
        self.assertEqual(response.status_code, 400)

    def test_password_mismatch_rejected(self):
        response = self._register(password=STRONG, confirm_password='Different-Pass-2026!')
        self.assertEqual(response.status_code, 400)

    def test_weak_password_rejected(self):
        response = self._register(password=WEAK, confirm_password=WEAK)
        self.assertEqual(response.status_code, 400)

    def test_client_cannot_assign_admin_or_teacher_privileges(self):
        response = self._register(
            is_superuser=True,
            is_staff=True,
            role='admin',
        )
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(email='ana.cruz@example.com')
        self.assertFalse(user.is_superuser)
        self.assertFalse(user.is_staff)
        self.assertEqual(response.json()['role'], 'student')

    def test_failed_registration_leaves_no_partial_records(self):
        User.objects.create_user('existing@example.com', password=STRONG)
        before_users = User.objects.count()
        before_profiles = StudentProfile.objects.count()
        response = self._register(email='existing@example.com')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(User.objects.count(), before_users)
        self.assertEqual(StudentProfile.objects.count(), before_profiles)

    # ---- throttling ----------------------------------------------------------
    def test_anonymous_registration_throttled(self):
        # Exhaust the anon throttle (5/min).
        for i in range(5):
            self._register(email=f'user{i}@example.com')
        response = self._register(email='throttled@example.com')
        self.assertEqual(response.status_code, 429)
