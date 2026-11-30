"""Tests for StudentProfile, RegistrationCode, and role detection.

Run:
    python manage.py test apps.core.test_student_models
"""
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.utils import timezone
from datetime import timedelta

from apps.core.models import StudentProfile, TeacherProfile, RegistrationCode
from apps.core.permissions import role_of, is_admin, is_teacher, is_student

User = get_user_model()


class StudentProfileModelTests(TestCase):
    """StudentProfile model behavior."""

    def test_create_student_profile(self):
        user = User.objects.create_user('student1', password='pw-test-123')
        profile = StudentProfile.objects.create(
            user=user,
            student_id='ST-2026-0001',
            program='BS Computer Science',
            year_level='2nd Year',
            section='A',
        )
        self.assertEqual(profile.student_id, 'ST-2026-0001')
        self.assertEqual(profile.program, 'BS Computer Science')
        self.assertEqual(profile.year_level, '2nd Year')
        self.assertEqual(profile.section, 'A')
        self.assertIsNotNone(profile.created_at)
        self.assertIsNotNone(profile.updated_at)

    def test_one_profile_per_user(self):
        user = User.objects.create_user('student2', password='pw-test-123')
        StudentProfile.objects.create(user=user, student_id='ST-2026-0002')
        with self.assertRaises(Exception):
            StudentProfile.objects.create(user=user, student_id='ST-2026-0003')

    def test_unique_student_id(self):
        User.objects.create_user('student3', password='pw-test-123')
        StudentProfile.objects.create(
            user=User.objects.get(username='student3'), student_id='ST-DUP')
        with self.assertRaises(Exception):
            user2 = User.objects.create_user('student4', password='pw-test-123')
            StudentProfile.objects.create(user=user2, student_id='ST-DUP')


class RegistrationCodeModelTests(TestCase):
    """RegistrationCode model behavior."""

    def test_create_registration_code(self):
        admin = User.objects.create_superuser('admin1', password='pw-test-123')
        code = RegistrationCode.objects.create(
            code='ABC-DEF-GHI-JKL',
            program='BS Computer Science',
            year_level='2nd Year',
            section='A',
            max_registrations=5,
            created_by=admin,
        )
        self.assertEqual(code.code, 'ABC-DEF-GHI-JKL')
        self.assertEqual(code.max_registrations, 5)
        self.assertEqual(code.registration_count, 0)
        self.assertTrue(code.is_active)
        self.assertIsNone(code.expires_at)
        self.assertIsNotNone(code.created_by)
        self.assertIsNotNone(code.created_at)
        self.assertIsNotNone(code.updated_at)

    def test_unique_registration_code(self):
        admin = User.objects.create_superuser('admin2', password='pw-test-123')
        RegistrationCode.objects.create(
            code='UNIQUE-CODE-1',
            max_registrations=1,
            created_by=admin,
        )
        with self.assertRaises(Exception):
            RegistrationCode.objects.create(
                code='UNIQUE-CODE-1',
                max_registrations=1,
                created_by=admin,
            )

    def test_expiration_field_behavior(self):
        admin = User.objects.create_superuser('admin3', password='pw-test-123')
        future = timezone.now() + timedelta(days=30)
        past = timezone.now() - timedelta(days=1)
        code_future = RegistrationCode.objects.create(
            code='EXP-FUTURE', max_registrations=1,
            expires_at=future, created_by=admin,
        )
        code_past = RegistrationCode.objects.create(
            code='EXP-PAST', max_registrations=1,
            expires_at=past, created_by=admin,
        )
        self.assertTrue(code_future.is_valid())
        self.assertFalse(code_past.is_valid())

    def test_registration_limit_validation(self):
        admin = User.objects.create_superuser('admin4', password='pw-test-123')
        # max_registrations must be > 0
        with self.assertRaises(ValidationError):
            code = RegistrationCode(
                code='LIMIT-0', max_registrations=0, created_by=admin,
            )
            code.full_clean()


class RoleDetectionTests(TestCase):
    """role_of() and is_student() behavior."""

    def test_unauthenticated_user_returns_none(self):
        self.assertIsNone(role_of(None))

    def test_admin_role_remains_admin(self):
        admin = User.objects.create_superuser('admin5', password='pw-test-123')
        self.assertEqual(role_of(admin), 'admin')
        self.assertTrue(is_admin(admin))
        self.assertFalse(is_student(admin))

    def test_existing_teacher_role_remains_teacher(self):
        teacher = User.objects.create_user('teacher_student', password='pw-test-123')
        TeacherProfile.objects.create(
            user=teacher, approval_status='approved')
        self.assertEqual(role_of(teacher), 'teacher')
        self.assertFalse(is_admin(teacher))
        self.assertFalse(is_student(teacher))

    def test_user_with_studentprofile_is_student(self):
        user = User.objects.create_user('student_role', password='pw-test-123')
        StudentProfile.objects.create(
            user=user, student_id='ST-ROLE-001',
            program='BS CS', year_level='1st Year', section='B',
        )
        self.assertEqual(role_of(user), 'student')
        self.assertTrue(is_student(user))
        self.assertFalse(is_admin(user))

    def test_ordinary_user_without_profile_has_no_role(self):
        user = User.objects.create_user('plain_user', password='pw-test-123')
        self.assertIsNone(role_of(user))
        self.assertFalse(is_student(user))
        self.assertFalse(is_teacher(user))


class RegistrationCodeValidityTests(TestCase):
    """RegistrationCode.is_valid() behavior."""

    def test_active_code_within_limit_is_valid(self):
        admin = User.objects.create_superuser('admin6', password='pw-test-123')
        code = RegistrationCode.objects.create(
            code='VALID-1', max_registrations=10,
            registration_count=3, created_by=admin,
        )
        self.assertTrue(code.is_valid())

    def test_inactive_code_is_not_valid(self):
        admin = User.objects.create_superuser('admin7', password='pw-test-123')
        code = RegistrationCode.objects.create(
            code='INACTIVE-1', max_registrations=10,
            is_active=False, created_by=admin,
        )
        self.assertFalse(code.is_valid())

    def test_expired_code_is_not_valid(self):
        admin = User.objects.create_superuser('admin8', password='pw-test-123')
        past = timezone.now() - timedelta(hours=1)
        code = RegistrationCode.objects.create(
            code='EXPIRED-1', max_registrations=10,
            expires_at=past, created_by=admin,
        )
        self.assertFalse(code.is_valid())

    def test_code_at_limit_is_not_valid(self):
        admin = User.objects.create_superuser('admin9', password='pw-test-123')
        code = RegistrationCode.objects.create(
            code='AT-LIMIT-1', max_registrations=2,
            registration_count=2, created_by=admin,
        )
        self.assertFalse(code.is_valid())

    def test_code_one_below_limit_is_valid(self):
        admin = User.objects.create_superuser('admin10', password='pw-test-123')
        code = RegistrationCode.objects.create(
            code='BELOW-LIMIT-1', max_registrations=2,
            registration_count=1, created_by=admin,
        )
        self.assertTrue(code.is_valid())

    def test_secure_code_generation_is_unique(self):
        admin = User.objects.create_superuser('admin11', password='pw-test-123')
        codes = set()
        for _ in range(100):
            from apps.core.models import generate_registration_code
            codes.add(generate_registration_code())
        self.assertEqual(len(codes), 100, 'Generated codes should be unique')

    def test_created_by_protects_admin_deletion(self):
        admin = User.objects.create_superuser('admin12', password='pw-test-123')
        code = RegistrationCode.objects.create(
            code='PROTECT-1', max_registrations=1, created_by=admin,
        )
        # Deleting the admin should be protected (PROTECT)
        with self.assertRaises(Exception):
            admin.delete()
        # Code should still exist
        self.assertTrue(RegistrationCode.objects.filter(code='PROTECT-1').exists())
