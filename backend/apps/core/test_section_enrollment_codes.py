"""Tests for SectionEnrollmentCode model (Stage 4C-3).

Run:
    python manage.py test apps.core.test_section_enrollment_codes --noinput
"""
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone
from datetime import timedelta

from apps.core.models import Course, SectionEnrollmentCode, TeacherProfile

User = get_user_model()


class SectionEnrollmentCodeModelTests(TestCase):
    """SectionEnrollmentCode model behavior."""

    def setUp(self):
        self.admin = User.objects.create_superuser('admin_sec', password='pw-test-123')
        self.teacher = User.objects.create_user('teacher_sec', password='pw-test-123')
        TeacherProfile.objects.create(
            user=self.teacher, approval_status='approved')
        self.course = Course.objects.create(
            code='DSP', name='Digital Signal Processing', section='A')

    def test_create_enrollment_code(self):
        code = SectionEnrollmentCode.objects.create(
            course=self.course,
            teacher=self.teacher,
            max_uses=10,
        )
        self.assertEqual(code.course, self.course)
        self.assertEqual(code.teacher, self.teacher)
        self.assertEqual(code.max_uses, 10)
        self.assertEqual(code.use_count, 0)
        self.assertTrue(code.is_active)
        self.assertIsNone(code.expires_at)
        self.assertIsNotNone(code.code)
        self.assertNotEqual(code.code, '')
        self.assertIsNotNone(code.created_at)
        self.assertIsNotNone(code.updated_at)

    def test_code_is_unique(self):
        SectionEnrollmentCode.objects.create(
            code='DUP-CODE', course=self.course, teacher=self.teacher,
            max_uses=5)
        with self.assertRaises(Exception):
            SectionEnrollmentCode.objects.create(
                code='DUP-CODE', course=self.course, teacher=self.teacher,
                max_uses=5)

    def test_secure_code_generation_is_unique(self):
        codes = set()
        for _ in range(100):
            from apps.core.models import generate_enrollment_code
            codes.add(generate_enrollment_code())
        self.assertEqual(len(codes), 100, 'Generated codes should be unique')

    def test_default_use_count_is_zero(self):
        code = SectionEnrollmentCode.objects.create(
            course=self.course, teacher=self.teacher, max_uses=5)
        self.assertEqual(code.use_count, 0)

    def test_active_status_defaults_true(self):
        code = SectionEnrollmentCode.objects.create(
            course=self.course, teacher=self.teacher, max_uses=5)
        self.assertTrue(code.is_active)

    def test_expiration_field_behavior(self):
        future = timezone.now() + timedelta(days=30)
        past = timezone.now() - timedelta(days=1)
        code_future = SectionEnrollmentCode.objects.create(
            code='EXP-FUTURE', course=self.course, teacher=self.teacher,
            max_uses=5, expires_at=future)
        code_past = SectionEnrollmentCode.objects.create(
            code='EXP-PAST', course=self.course, teacher=self.teacher,
            max_uses=5, expires_at=past)
        self.assertTrue(code_future.is_valid())
        self.assertFalse(code_past.is_valid())

    def test_max_uses_validation(self):
        with self.assertRaises(ValidationError):
            code = SectionEnrollmentCode(
                code='LIMIT-0', course=self.course, teacher=self.teacher,
                max_uses=0)
            code.full_clean()

    def test_negative_max_uses_rejected(self):
        with self.assertRaises(ValidationError):
            code = SectionEnrollmentCode(
                code='LIMIT-NEG', course=self.course, teacher=self.teacher,
                max_uses=-1)
            code.full_clean()

    def test_teacher_course_association(self):
        """Code is linked to both its creating teacher and its course."""
        other_course = Course.objects.create(
            code='MATH', name='Mathematics', section='B')
        code = SectionEnrollmentCode.objects.create(
            code='TEACH-COURSE', course=other_course, teacher=self.teacher,
            max_uses=3)
        self.assertEqual(code.teacher, self.teacher)
        self.assertEqual(code.course, other_course)
        # Reverse relationships work
        self.assertIn(code, self.teacher.created_enrollment_codes.all())
        self.assertIn(code, other_course.enrollment_codes.all())

    def test_inactive_code_is_not_valid(self):
        code = SectionEnrollmentCode.objects.create(
            code='INACTIVE-1', course=self.course, teacher=self.teacher,
            max_uses=10, is_active=False)
        self.assertFalse(code.is_valid())

    def test_code_at_limit_is_not_valid(self):
        code = SectionEnrollmentCode.objects.create(
            code='AT-LIMIT-1', course=self.course, teacher=self.teacher,
            max_uses=2, use_count=2)
        self.assertFalse(code.is_valid())

    def test_code_one_below_limit_is_valid(self):
        code = SectionEnrollmentCode.objects.create(
            code='BELOW-LIMIT-1', course=self.course, teacher=self.teacher,
            max_uses=2, use_count=1)
        self.assertTrue(code.is_valid())

    def test_existing_registration_code_unaffected(self):
        """RegistrationCode still works independently."""
        from apps.core.models import RegistrationCode
        reg_code = RegistrationCode.objects.create(
            code='REG-CODE-1', max_registrations=5, created_by=self.admin)
        self.assertEqual(reg_code.code, 'REG-CODE-1')
        self.assertEqual(reg_code.max_registrations, 5)
        self.assertTrue(RegistrationCode.objects.filter(code='REG-CODE-1').exists())
