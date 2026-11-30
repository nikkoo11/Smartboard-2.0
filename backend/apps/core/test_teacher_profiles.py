"""Tests for TeacherProfile model and role detection (Stage 4C-1).

Run:
    python manage.py test apps.core.test_teacher_profiles --noinput
"""
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from apps.core.models import StudentProfile, TeacherProfile
from apps.core.permissions import role_of, is_admin, is_teacher, is_student

User = get_user_model()


class TeacherProfileModelTests(TestCase):
    """TeacherProfile model behavior."""

    def test_create_teacher_profile_pending(self):
        user = User.objects.create_user('pending_teacher', password='pw-test-123')
        profile = TeacherProfile.objects.create(
            user=user, approval_status='pending')
        self.assertEqual(user.teacher_profile, profile)
        self.assertEqual(profile.approval_status, 'pending')
        self.assertFalse(profile.is_approved())
        self.assertIsNotNone(profile.created_at)
        self.assertIsNotNone(profile.updated_at)

    def test_create_teacher_profile_approved(self):
        user = User.objects.create_user('approved_teacher', password='pw-test-123')
        profile = TeacherProfile.objects.create(
            user=user, approval_status='approved')
        self.assertTrue(profile.is_approved())

    def test_create_teacher_profile_rejected(self):
        user = User.objects.create_user('rejected_teacher', password='pw-test-123')
        profile = TeacherProfile.objects.create(
            user=user, approval_status='rejected')
        self.assertFalse(profile.is_approved())
        self.assertEqual(profile.approval_status, 'rejected')

    def test_one_profile_per_user(self):
        user = User.objects.create_user('single_profile_teacher', password='pw-test-123')
        TeacherProfile.objects.create(user=user, approval_status='pending')
        with self.assertRaises(Exception):
            TeacherProfile.objects.create(user=user, approval_status='approved')


class RoleDetectionTests(TestCase):
    """role_of(), is_teacher(), is_student(), is_admin() behavior."""

    def test_unauthenticated_user_returns_none(self):
        self.assertIsNone(role_of(None))

    def test_admin_role_remains_admin(self):
        admin = User.objects.create_superuser('admin_role', password='pw-test-123')
        self.assertEqual(role_of(admin), 'admin')
        self.assertTrue(is_admin(admin))
        self.assertFalse(is_teacher(admin))
        self.assertFalse(is_student(admin))

    def test_existing_teacher_with_approved_profile_is_teacher(self):
        """Legacy teacher with approved TeacherProfile retains teacher role."""
        teacher = User.objects.create_user('legacy_teacher', password='pw-test-123')
        TeacherProfile.objects.create(
            user=teacher, approval_status='approved')
        self.assertEqual(role_of(teacher), 'teacher')
        self.assertTrue(is_teacher(teacher))
        self.assertFalse(is_admin(teacher))
        self.assertFalse(is_student(teacher))

    def test_student_with_studentprofile_is_student(self):
        """User with StudentProfile is student, not teacher."""
        student = User.objects.create_user('student_role', password='pw-test-123')
        StudentProfile.objects.create(
            user=student, student_id='ST-ROLE-001',
            program='BS CS', year_level='1st Year', section='B',
        )
        self.assertEqual(role_of(student), 'student')
        self.assertTrue(is_student(student))
        self.assertFalse(is_teacher(student))
        self.assertFalse(is_admin(student))

    def test_pending_teacher_has_no_teacher_role(self):
        """Pending TeacherProfile does NOT grant teacher access."""
        user = User.objects.create_user('pending_t', password='pw-test-123')
        TeacherProfile.objects.create(
            user=user, approval_status='pending')
        self.assertIsNone(role_of(user))
        self.assertFalse(is_teacher(user))
        self.assertFalse(is_admin(user))

    def test_rejected_teacher_has_no_teacher_role(self):
        """Rejected TeacherProfile does NOT grant teacher access."""
        user = User.objects.create_user('rejected_t', password='pw-test-123')
        TeacherProfile.objects.create(
            user=user, approval_status='rejected')
        self.assertIsNone(role_of(user))
        self.assertFalse(is_teacher(user))
        self.assertFalse(is_admin(user))

    def test_ordinary_user_without_profile_has_no_role(self):
        """User with no profile at all has no role (not auto-teacher)."""
        user = User.objects.create_user('plain_user', password='pw-test-123')
        self.assertIsNone(role_of(user))
        self.assertFalse(is_teacher(user))
        self.assertFalse(is_admin(user))
        self.assertFalse(is_student(user))


class ExistingTeacherCompatibilityTests(TestCase):
    """Existing teacher accounts must not lose access after migration."""

    def test_legacy_teacher_created_before_migration_gets_approved_profile(self):
        """Simulates existing teachers that existed before Stage 4C-1 migration."""
        teacher = User.objects.create_user('legacy_t', password='pw-test-123')
        # This is what the data migration does for pre-existing users:
        TeacherProfile.objects.get_or_create(
            user=teacher,
            defaults={'approval_status': 'approved'},
        )
        # After migration, the legacy teacher must still be a teacher.
        self.assertEqual(role_of(teacher), 'teacher')
        self.assertTrue(is_teacher(teacher))

    def test_existing_teacher_can_access_sessions(self):
        """Legacy teacher with approved profile passes is_teacher() checks."""
        from apps.core.permissions import can_access_session
        teacher = User.objects.create_user('session_t', password='pw-test-123')
        TeacherProfile.objects.create(
            user=teacher, approval_status='approved')
        self.assertTrue(is_teacher(teacher))

    def test_admin_still_admin_without_teacher_profile(self):
        """Superusers don't need TeacherProfile to be admin."""
        admin = User.objects.create_superuser('admin_no_profile', password='pw-test-123')
        self.assertEqual(role_of(admin), 'admin')
        self.assertFalse(hasattr(admin, 'teacher_profile'))
        self.assertFalse(is_teacher(admin))
