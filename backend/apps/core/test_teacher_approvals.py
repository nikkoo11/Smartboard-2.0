"""Tests for teacher approval and rejection API (Stage 4C-6).

Run:
    python manage.py test apps.core.test_teacher_approvals --noinput
"""
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.core.models import Notification, TeacherProfile

User = get_user_model()

STRONG = 'Classroom-Pass-2026!'


def items(response):
    data = response.json()
    return data['results'] if isinstance(data, dict) and 'results' in data else data


class TeacherApprovalTests(TestCase):
    """Admin teacher approval/rejection endpoint behavior."""

    def setUp(self):
        self.client = APIClient()
        cache.clear()

        # Create admin and pending teachers
        self.admin = User.objects.create_superuser('admin_approval', password=STRONG)
        self.teacher1_user = User.objects.create_user('pending_t1', password=STRONG)
        self.teacher1 = TeacherProfile.objects.create(user=self.teacher1_user, approval_status='pending')

        self.teacher2_user = User.objects.create_user('pending_t2', password=STRONG)
        self.teacher2 = TeacherProfile.objects.create(user=self.teacher2_user, approval_status='pending')

        # An already-approved teacher (should not be listable as pending)
        self.approved_teacher_user = User.objects.create_user('approved_t', password=STRONG)
        self.approved_teacher = TeacherProfile.objects.create(user=self.approved_teacher_user, approval_status='approved')

        # An already-rejected teacher
        self.rejected_teacher_user = User.objects.create_user('rejected_t', password=STRONG)
        self.rejected_teacher = TeacherProfile.objects.create(user=self.rejected_teacher_user, approval_status='rejected')

        # A student
        self.student = User.objects.create_user('student_approval', password=STRONG)
        from apps.core.models import StudentProfile
        StudentProfile.objects.create(
            user=self.student, student_id='ST-APPROVAL-001',
            program='BS CS', year_level='1st Year', section='A',
        )

    def tearDown(self):
        cache.clear()

    def _auth_admin(self):
        client = APIClient()
        client.force_authenticate(self.admin)
        return client

    def _auth_teacher(self):
        client = APIClient()
        client.force_authenticate(self.teacher1_user)
        return client

    def _auth_student(self):
        client = APIClient()
        client.force_authenticate(self.student)
        return client

    # ---- who may use the endpoints -----------------------------------------
    def test_anonymous_is_blocked(self):
        client = APIClient()
        self.assertIn(client.get('/api/teacher-approvals/').status_code, (401, 403))

    def test_teacher_cannot_access_approval_endpoints(self):
        client = self._auth_teacher()
        self.assertEqual(client.get('/api/teacher-approvals/').status_code, 403)

    def test_student_cannot_access_approval_endpoints(self):
        client = self._auth_student()
        self.assertEqual(client.get('/api/teacher-approvals/').status_code, 403)

    # ---- admin lists pending teachers --------------------------------------
    def test_admin_lists_pending_teachers(self):
        client = self._auth_admin()
        response = client.get('/api/teacher-approvals/')
        self.assertEqual(response.status_code, 200)
        rows = items(response)
        usernames = [r['username'] for r in rows]
        self.assertIn('pending_t1', usernames)
        self.assertIn('pending_t2', usernames)
        self.assertNotIn('approved_t', usernames)
        self.assertNotIn('rejected_t', usernames)

    def test_admin_retrieves_pending_teacher(self):
        client = self._auth_admin()
        response = client.get(f'/api/teacher-approvals/{self.teacher1.id}/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['username'], 'pending_t1')
        self.assertEqual(data['approval_status'], 'pending')
        self.assertIn('date_joined', data)

    # ---- admin approves a teacher ------------------------------------------
    def test_admin_approves_teacher(self):
        client = self._auth_admin()
        response = client.post(f'/api/teacher-approvals/{self.teacher1.id}/approve/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['detail'], 'Teacher approved successfully.')
        self.assertEqual(data['teacher']['approval_status'], 'approved')

        # Verify profile updated
        self.teacher1_user.refresh_from_db()
        profile = TeacherProfile.objects.get(user=self.teacher1_user)
        self.assertEqual(profile.approval_status, 'approved')

        # Verify role_of now returns 'teacher'
        from apps.core.permissions import role_of
        self.assertEqual(role_of(self.teacher1_user), 'teacher')

    def test_approved_teacher_receives_notification(self):
        client = self._auth_admin()
        client.post(f'/api/teacher-approvals/{self.teacher1.id}/approve/')
        notifications = Notification.objects.filter(recipient=self.teacher1_user)
        self.assertEqual(notifications.count(), 1)
        self.assertEqual(notifications.first().verb, 'teacher_approved')
        self.assertEqual(notifications.first().actor, self.admin)

    # ---- admin rejects a teacher -------------------------------------------
    def test_admin_rejects_teacher(self):
        client = self._auth_admin()
        response = client.post(f'/api/teacher-approvals/{self.teacher2.id}/reject/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['detail'], 'Teacher rejected successfully.')
        self.assertEqual(data['teacher']['approval_status'], 'rejected')

        # Verify profile updated
        self.teacher2_user.refresh_from_db()
        profile = TeacherProfile.objects.get(user=self.teacher2_user)
        self.assertEqual(profile.approval_status, 'rejected')

        # Verify role_of does NOT return 'teacher'
        from apps.core.permissions import role_of
        self.assertIsNone(role_of(self.teacher2_user))

    def test_rejected_teacher_receives_notification(self):
        client = self._auth_admin()
        client.post(f'/api/teacher-approvals/{self.teacher2.id}/reject/')
        notifications = Notification.objects.filter(recipient=self.teacher2_user)
        self.assertEqual(notifications.count(), 1)
        self.assertEqual(notifications.first().verb, 'teacher_rejected')
        self.assertEqual(notifications.first().actor, self.admin)

    # ---- admin registration notification -----------------------------------
    def test_admin_receives_notification_after_teacher_registration(self):
        from django.core.cache import cache as django_cache
        django_cache.clear()
        # Clear existing notifications for admin
        Notification.objects.filter(recipient=self.admin).delete()

        client = APIClient()
        response = client.post('/api/auth/register/teacher/', {
            'full_name': 'New Teacher',
            'email': 'new.teacher@example.com',
            'password': STRONG,
            'confirm_password': STRONG,
        }, format='json')
        self.assertEqual(response.status_code, 201)

        # Admin should have received a notification
        admin_notifications = Notification.objects.filter(
            recipient=self.admin, verb='teacher_registered'
        )
        self.assertEqual(admin_notifications.count(), 1)
        self.assertIn('New Teacher', admin_notifications.first().description)

    def test_multiple_admins_receive_registration_notifications(self):
        from django.core.cache import cache as django_cache
        django_cache.clear()
        Notification.objects.filter(recipient=self.admin).delete()

        # Create a second admin
        admin2 = User.objects.create_superuser('admin2_approval', password=STRONG)

        client = APIClient()
        response = client.post('/api/auth/register/teacher/', {
            'full_name': 'Another Teacher',
            'email': 'another.teacher@example.com',
            'password': STRONG,
            'confirm_password': STRONG,
        }, format='json')
        self.assertEqual(response.status_code, 201)

        # Both admins should have received notifications
        for admin in [self.admin, admin2]:
            notifications = Notification.objects.filter(
                recipient=admin, verb='teacher_registered'
            )
            self.assertEqual(notifications.count(), 1)

    # ---- repeated approval/rejection ---------------------------------------
    def test_repeated_approval_is_handled_safely(self):
        client = self._auth_admin()
        # First approval
        response1 = client.post(f'/api/teacher-approvals/{self.teacher1.id}/approve/')
        self.assertEqual(response1.status_code, 200)
        # Second approval on already-approved teacher
        response2 = client.post(f'/api/teacher-approvals/{self.teacher1.id}/approve/')
        self.assertEqual(response2.status_code, 400)
        self.assertIn('already approved', response2.json()['detail'])

    def test_repeated_rejection_is_handled_safely(self):
        client = self._auth_admin()
        # First rejection
        response1 = client.post(f'/api/teacher-approvals/{self.teacher2.id}/reject/')
        self.assertEqual(response1.status_code, 200)
        # Second rejection on already-rejected teacher
        response2 = client.post(f'/api/teacher-approvals/{self.teacher2.id}/reject/')
        self.assertEqual(response2.status_code, 400)
        self.assertIn('already rejected', response2.json()['detail'])

    def test_non_pending_teacher_cannot_be_approved(self):
        """An already-approved teacher cannot be approved again."""
        client = self._auth_admin()
        response = client.post(f'/api/teacher-approvals/{self.approved_teacher.id}/approve/')
        self.assertEqual(response.status_code, 400)

    def test_non_pending_teacher_cannot_be_rejected(self):
        """An already-rejected teacher cannot be rejected again."""
        client = self._auth_admin()
        response = client.post(f'/api/teacher-approvals/{self.rejected_teacher.id}/reject/')
        self.assertEqual(response.status_code, 400)

    # ---- client cannot manipulate approval status --------------------------
    def test_client_cannot_set_approval_status(self):
        """The serializer is read-only; clients cannot change approval_status."""
        client = self._auth_admin()
        response = client.patch(f'/api/teacher-approvals/{self.teacher1.id}/', {
            'approval_status': 'approved',
        }, format='json')
        # The serializer has all fields as read-only, so this should be ignored
        # or return an error. Either way, the profile should not change.
        self.teacher1_user.refresh_from_db()
        profile = TeacherProfile.objects.get(user=self.teacher1_user)
        self.assertEqual(profile.approval_status, 'pending')
