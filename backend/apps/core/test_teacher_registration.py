"""Tests for teacher self-registration API (Stage 4C-5).

Run:
    python manage.py test apps.core.test_teacher_registration --noinput
"""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.core.models import TeacherProfile

User = get_user_model()

STRONG = 'Classroom-Pass-2026!'
WEAK = 'abc'


class TeacherRegistrationTests(TestCase):
    """Teacher self-registration endpoint behavior."""

    def setUp(self):
        self.client = APIClient()
        cache.clear()

    def tearDown(self):
        cache.clear()

    def _register_payload(self, **overrides):
        payload = {
            'first_name': 'Bob',
            'last_name': 'Teacher',
            'email': 'bob.teacher@example.com',
            'password': STRONG,
            'confirm_password': STRONG,
        }
        payload.update(overrides)
        return payload

    def _register(self, **overrides):
        return self.client.post(
            '/api/auth/register/teacher/',
            self._register_payload(**overrides),
            format='json',
        )

    # ---- successful registration -------------------------------------------
    def test_successful_teacher_registration(self):
        response = self._register()
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data['display_name'], 'Bob Teacher')
        self.assertEqual(data['email'], 'bob.teacher@example.com')
        self.assertEqual(data['role'], None)  # pending -> no teacher role
        self.assertNotIn('password', data)

        user = User.objects.get(email='bob.teacher@example.com')
        self.assertEqual(user.first_name, 'Bob')
        self.assertEqual(user.last_name, 'Teacher')
        self.assertFalse(user.is_superuser)
        self.assertFalse(user.is_staff)

        profile = TeacherProfile.objects.get(user=user)
        self.assertEqual(profile.approval_status, 'pending')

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
        response = self._register(full_name='Bob Teacher', first_name='', last_name='', email='bob.teacher@example.com')
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(email='bob.teacher@example.com')
        self.assertEqual(user.first_name, 'Bob')
        self.assertEqual(user.last_name, 'Teacher')

    def test_pending_approval_status(self):
        self._register()
        user = User.objects.get(email='bob.teacher@example.com')
        profile = TeacherProfile.objects.get(user=user)
        self.assertEqual(profile.approval_status, 'pending')
        self.assertFalse(profile.is_approved())

    def test_pending_teacher_has_no_teacher_role(self):
        response = self._register()
        self.assertEqual(response.status_code, 201)
        self.assertIsNone(response.json()['role'])

    # ---- rejection cases -----------------------------------------------------
    def test_duplicate_email_rejected(self):
        self._register()
        response = self._register(email='bob.teacher@example.com')
        self.assertEqual(response.status_code, 400)

    def test_missing_required_fields_rejected(self):
        response = self.client.post(
            '/api/auth/register/teacher/',
            {'email': 'bob.teacher@example.com'},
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
            approval_status='approved',
        )
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(email='bob.teacher@example.com')
        self.assertFalse(user.is_superuser)
        self.assertFalse(user.is_staff)
        profile = TeacherProfile.objects.get(user=user)
        self.assertEqual(profile.approval_status, 'pending')
        self.assertEqual(response.json()['role'], None)

    def test_failed_registration_leaves_no_partial_records(self):
        User.objects.create_user('existing@example.com', password=STRONG)
        before_users = User.objects.count()
        before_profiles = TeacherProfile.objects.count()
        response = self._register(email='existing@example.com')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(User.objects.count(), before_users)
        self.assertEqual(TeacherProfile.objects.count(), before_profiles)

    # ---- throttling ----------------------------------------------------------
    def test_anonymous_registration_throttled(self):
        # Exhaust the anon throttle (5/min).
        for i in range(5):
            self._register(email=f'user{i}@example.com')
        response = self._register(email='throttled@example.com')
        self.assertEqual(response.status_code, 429)
