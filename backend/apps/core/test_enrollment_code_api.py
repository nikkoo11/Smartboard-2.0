"""Tests for teacher enrollment code API (Phase A).

Run:
    python manage.py test apps.core.test_enrollment_code_api --noinput
"""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from datetime import timedelta
from rest_framework.test import APIClient
from rest_framework import status

from apps.core.models import (Course, SectionEnrollmentCode, TeacherProfile,
                               StudentProfile, TeacherCourseAssignment)

User = get_user_model()

STRONG = 'Classroom-Pass-2026!'


def items(response):
    data = response.json()
    return data['results'] if isinstance(data, dict) and 'results' in data else data


class EnrollmentCodeAPITests(TestCase):
    """Teacher enrollment code API behavior."""

    def setUp(self):
        self.client = APIClient()

        # Create an approved teacher
        self.teacher = User.objects.create_user('teacher_api', password=STRONG)
        TeacherProfile.objects.create(user=self.teacher, approval_status='approved')

        # Create a pending teacher
        self.pending_teacher = User.objects.create_user('pending_teacher', password=STRONG)
        TeacherProfile.objects.create(user=self.pending_teacher, approval_status='pending')

        # Create a rejected teacher
        self.rejected_teacher = User.objects.create_user('rejected_teacher', password=STRONG)
        TeacherProfile.objects.create(user=self.rejected_teacher, approval_status='rejected')

        # Create another approved teacher (for cross-teacher tests)
        self.teacher2 = User.objects.create_user('teacher2_api', password=STRONG)
        TeacherProfile.objects.create(user=self.teacher2, approval_status='approved')

        # Create an admin
        self.admin = User.objects.create_superuser('admin_api', password=STRONG)

        # Create a student
        self.student = User.objects.create_user('student_api', password=STRONG)
        StudentProfile.objects.create(
            user=self.student,
            student_id='ST-API-001',
            program='',
            year_level='',
            section='',
        )

        # Create courses
        self.course1 = Course.objects.create(
            code='DSP', name='Digital Signal Processing',
            year_level='2nd Year', section='A')
        self.course2 = Course.objects.create(
            code='MATH', name='Mathematics',
            year_level='3rd Year', section='B')

        # Create teacher-course assignments for testing
        TeacherCourseAssignment.objects.create(
            teacher=self.teacher, course=self.course1, assigned_by=self.admin, is_active=True)
        TeacherCourseAssignment.objects.create(
            teacher=self.teacher, course=self.course2, assigned_by=self.admin, is_active=True)
        TeacherCourseAssignment.objects.create(
            teacher=self.teacher2, course=self.course1, assigned_by=self.admin, is_active=True)
        TeacherCourseAssignment.objects.create(
            teacher=self.teacher2, course=self.course2, assigned_by=self.admin, is_active=True)

    def _auth(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    # ---- create enrollment code ---------------------------------------------
    def test_approved_teacher_can_create_enrollment_code(self):
        client = self._auth(self.teacher)
        response = client.post(
            '/api/enrollment-codes/',
            {'course_id': self.course1.id, 'max_uses': 10},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        data = response.json()
        self.assertIn('code', data)
        self.assertEqual(data['course']['id'], self.course1.id)
        self.assertEqual(data['course']['code'], 'DSP')
        self.assertEqual(data['max_uses'], 10)
        self.assertEqual(data['use_count'], 0)
        self.assertTrue(data['is_active'])
        self.assertEqual(data['teacher'], self.teacher.id)

    def test_pending_teacher_cannot_create_enrollment_code(self):
        client = self._auth(self.pending_teacher)
        response = client.post(
            '/api/enrollment-codes/',
            {'course_id': self.course1.id, 'max_uses': 10},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_rejected_teacher_cannot_create_enrollment_code(self):
        client = self._auth(self.rejected_teacher)
        response = client.post(
            '/api/enrollment-codes/',
            {'course_id': self.course1.id, 'max_uses': 10},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_student_cannot_create_enrollment_code(self):
        client = self._auth(self.student)
        response = client.post(
            '/api/enrollment-codes/',
            {'course_id': self.course1.id, 'max_uses': 10},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_anonymous_cannot_create_enrollment_code(self):
        client = APIClient()
        response = client.post(
            '/api/enrollment-codes/',
            {'course_id': self.course1.id, 'max_uses': 10},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_create_enrollment_code_with_optional_fields(self):
        client = self._auth(self.teacher)
        future = timezone.now() + timedelta(days=30)
        response = client.post(
            '/api/enrollment-codes/',
            {
                'course_id': self.course1.id,
                'max_uses': 5,
                'expires_at': future.isoformat(),
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        data = response.json()
        self.assertEqual(data['max_uses'], 5)
        self.assertIsNotNone(data['expires_at'])

    def test_create_enrollment_code_invalid_course_rejected(self):
        client = self._auth(self.teacher)
        response = client.post(
            '/api/enrollment-codes/',
            {'course_id': 99999, 'max_uses': 10},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_enrollment_code_max_uses_must_be_positive(self):
        client = self._auth(self.teacher)
        response = client.post(
            '/api/enrollment-codes/',
            {'course_id': self.course1.id, 'max_uses': 0},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_enrollment_code_expires_in_past_rejected(self):
        client = self._auth(self.teacher)
        past = timezone.now() - timedelta(hours=1)
        response = client.post(
            '/api/enrollment-codes/',
            {'course_id': self.course1.id, 'max_uses': 10, 'expires_at': past.isoformat()},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_code_generated_server_side_not_client_chosen(self):
        """Client cannot supply their own code value."""
        client = self._auth(self.teacher)
        response = client.post(
            '/api/enrollment-codes/',
            {'course_id': self.course1.id, 'max_uses': 10, 'code': 'MY-CUSTOM-CODE'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        data = response.json()
        self.assertNotEqual(data['code'], 'MY-CUSTOM-CODE')
        self.assertTrue(len(data['code']) > 20)  # secrets.token_urlsafe(16) ~ 22 chars

    # ---- list my enrollment codes -------------------------------------------
    def test_teacher_lists_only_their_own_codes(self):
        # Teacher 1 creates two codes
        client1 = self._auth(self.teacher)
        client1.post('/api/enrollment-codes/', {'course_id': self.course1.id, 'max_uses': 5}, format='json')
        client1.post('/api/enrollment-codes/', {'course_id': self.course2.id, 'max_uses': 5}, format='json')

        # Teacher 2 creates one code
        client2 = self._auth(self.teacher2)
        client2.post('/api/enrollment-codes/', {'course_id': self.course1.id, 'max_uses': 5}, format='json')

        # Teacher 1 lists - should see only their 2 codes
        response = client1.get('/api/enrollment-codes/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = items(response)
        self.assertEqual(len(data), 2)
        for code in data:
            self.assertEqual(code['teacher'], self.teacher.id)

        # Teacher 2 lists - should see only their 1 code
        response = client2.get('/api/enrollment-codes/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = items(response)
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]['teacher'], self.teacher2.id)

    def test_list_includes_course_info_and_status(self):
        client = self._auth(self.teacher)
        client.post('/api/enrollment-codes/', {'course_id': self.course1.id, 'max_uses': 5}, format='json')
        response = client.get('/api/enrollment-codes/')
        data = items(response)
        self.assertEqual(len(data), 1)
        code = data[0]
        self.assertIn('course', code)
        self.assertEqual(code['course']['code'], 'DSP')
        self.assertEqual(code['course']['section'], 'A')
        self.assertIn('max_uses', code)
        self.assertIn('use_count', code)
        self.assertIn('expires_at', code)
        self.assertIn('is_active', code)
        self.assertIn('created_at', code)
        self.assertIn('updated_at', code)

    def test_pending_teacher_cannot_list_codes(self):
        client = self._auth(self.pending_teacher)
        response = client.get('/api/enrollment-codes/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_student_cannot_list_codes(self):
        client = self._auth(self.student)
        response = client.get('/api/enrollment-codes/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    # ---- retrieve one code --------------------------------------------------
    def test_teacher_can_retrieve_own_code(self):
        client = self._auth(self.teacher)
        create_resp = client.post('/api/enrollment-codes/', {'course_id': self.course1.id, 'max_uses': 5}, format='json')
        code_id = create_resp.json()['id']

        response = client.get(f'/api/enrollment-codes/{code_id}/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertEqual(data['id'], code_id)
        self.assertEqual(data['teacher'], self.teacher.id)

    def test_teacher_cannot_retrieve_another_teachers_code(self):
        client1 = self._auth(self.teacher)
        create_resp = client1.post('/api/enrollment-codes/', {'course_id': self.course1.id, 'max_uses': 5}, format='json')
        code_id = create_resp.json()['id']

        client2 = self._auth(self.teacher2)
        response = client2.get(f'/api/enrollment-codes/{code_id}/')
        # Should return 404 because queryset filters to owning teacher
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    # ---- update enrollment code ---------------------------------------------
    def test_teacher_can_update_own_code(self):
        client = self._auth(self.teacher)
        create_resp = client.post('/api/enrollment-codes/', {'course_id': self.course1.id, 'max_uses': 5}, format='json')
        code_id = create_resp.json()['id']

        future = timezone.now() + timedelta(days=60)
        response = client.patch(
            f'/api/enrollment-codes/{code_id}/',
            {'max_uses': 10, 'expires_at': future.isoformat()},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertEqual(data['max_uses'], 10)
        self.assertIsNotNone(data['expires_at'])

    def test_teacher_cannot_update_another_teachers_code(self):
        client1 = self._auth(self.teacher)
        create_resp = client1.post('/api/enrollment-codes/', {'course_id': self.course1.id, 'max_uses': 5}, format='json')
        code_id = create_resp.json()['id']

        client2 = self._auth(self.teacher2)
        response = client2.patch(
            f'/api/enrollment-codes/{code_id}/',
            {'max_uses': 10},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_cannot_lower_max_uses_below_use_count(self):
        client = self._auth(self.teacher)
        create_resp = client.post('/api/enrollment-codes/', {'course_id': self.course1.id, 'max_uses': 5}, format='json')
        code_id = create_resp.json()['id']

        # Simulate 3 uses
        code = SectionEnrollmentCode.objects.get(id=code_id)
        code.use_count = 3
        code.save()

        # Try to lower max_uses to 2
        response = client.patch(
            f'/api/enrollment-codes/{code_id}/',
            {'max_uses': 2},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_can_increase_max_uses_above_use_count(self):
        client = self._auth(self.teacher)
        create_resp = client.post('/api/enrollment-codes/', {'course_id': self.course1.id, 'max_uses': 5}, format='json')
        code_id = create_resp.json()['id']

        code = SectionEnrollmentCode.objects.get(id=code_id)
        code.use_count = 3
        code.save()

        response = client.patch(
            f'/api/enrollment-codes/{code_id}/',
            {'max_uses': 10},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()['max_uses'], 10)

    def test_cannot_update_readonly_fields(self):
        client = self._auth(self.teacher)
        create_resp = client.post('/api/enrollment-codes/', {'course_id': self.course1.id, 'max_uses': 5}, format='json')
        code_id = create_resp.json()['id']
        original_code = create_resp.json()['code']
        original_teacher = create_resp.json()['teacher']

        response = client.patch(
            f'/api/enrollment-codes/{code_id}/',
            {'code': 'HACKED-CODE', 'teacher': self.teacher2.id, 'use_count': 999},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertEqual(data['code'], original_code)
        self.assertEqual(data['teacher'], original_teacher)
        self.assertEqual(data['use_count'], 0)

    # ---- deactivate (soft delete) -------------------------------------------
    def test_teacher_can_deactivate_own_code(self):
        client = self._auth(self.teacher)
        create_resp = client.post('/api/enrollment-codes/', {'course_id': self.course1.id, 'max_uses': 5}, format='json')
        code_id = create_resp.json()['id']

        response = client.delete(f'/api/enrollment-codes/{code_id}/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()['detail'], 'Enrollment code deactivated.')

        # Code should be inactive but still exist
        code = SectionEnrollmentCode.objects.get(id=code_id)
        self.assertFalse(code.is_active)

        # Should still appear in list
        response = client.get('/api/enrollment-codes/')
        data = items(response)
        self.assertEqual(len(data), 1)
        self.assertFalse(data[0]['is_active'])

    def test_teacher_cannot_deactivate_another_teachers_code(self):
        client1 = self._auth(self.teacher)
        create_resp = client1.post('/api/enrollment-codes/', {'course_id': self.course1.id, 'max_uses': 5}, format='json')
        code_id = create_resp.json()['id']

        client2 = self._auth(self.teacher2)
        response = client2.delete(f'/api/enrollment-codes/{code_id}/')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        # Code should still be active
        code = SectionEnrollmentCode.objects.get(id=code_id)
        self.assertTrue(code.is_active)

    def test_deactivated_code_rejected_by_student_enrollment(self):
        """Deactivated codes cannot be used for student enrollment."""
        client = self._auth(self.teacher)
        create_resp = client.post('/api/enrollment-codes/', {'course_id': self.course1.id, 'max_uses': 5}, format='json')
        code_value = create_resp.json()['code']
        code_id = create_resp.json()['id']

        # Deactivate it
        client.delete(f'/api/enrollment-codes/{code_id}/')

        # Student tries to use it
        student_client = self._auth(self.student)
        response = student_client.post(
            '/api/student/join-section/',
            {'code': code_value},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    # ---- expired code rejected by student enrollment ------------------------
    def test_expired_code_rejected_by_student_enrollment(self):
        """Expired codes cannot be used for student enrollment."""
        client = self._auth(self.teacher)
        future = timezone.now() + timedelta(days=30)
        create_resp = client.post(
            '/api/enrollment-codes/',
            {'course_id': self.course1.id, 'max_uses': 5, 'expires_at': future.isoformat()},
            format='json',
        )
        self.assertEqual(create_resp.status_code, status.HTTP_201_CREATED)
        code_value = create_resp.json()['code']
        code_id = create_resp.json()['id']

        # Manually expire the code
        code = SectionEnrollmentCode.objects.get(id=code_id)
        code.expires_at = timezone.now() - timedelta(hours=1)
        code.save()

        # Student tries to use it
        student_client = self._auth(self.student)
        response = student_client.post(
            '/api/student/join-section/',
            {'code': code_value},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    # ---- use_count validation -----------------------------------------------
    def test_code_at_max_uses_rejected_by_student_enrollment(self):
        client = self._auth(self.teacher)
        create_resp = client.post('/api/enrollment-codes/', {'course_id': self.course1.id, 'max_uses': 2}, format='json')
        code_value = create_resp.json()['code']
        code_id = create_resp.json()['id']

        # Use it twice (max_uses=2)
        student_client = self._auth(self.student)
        student_client.post('/api/student/join-section/', {'code': code_value}, format='json')

        # Create another student
        student2 = User.objects.create_user('student2_api', password=STRONG)
        StudentProfile.objects.create(user=student2, student_id='ST-API-002')
        student2_client = self._auth(student2)
        student2_client.post('/api/student/join-section/', {'code': code_value}, format='json')

        # Third student should be rejected
        student3 = User.objects.create_user('student3_api', password=STRONG)
        StudentProfile.objects.create(user=student3, student_id='ST-API-003')
        student3_client = self._auth(student3)
        response = student3_client.post('/api/student/join-section/', {'code': code_value}, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    # ---- existing student enrollment tests still pass -----------------------
    def test_existing_student_enrollment_behavior_unchanged(self):
        """Verify the existing student_join_section endpoint still works."""
        client = self._auth(self.teacher)
        create_resp = client.post('/api/enrollment-codes/', {'course_id': self.course1.id, 'max_uses': 5}, format='json')
        code_value = create_resp.json()['code']

        student_client = self._auth(self.student)
        response = student_client.post(
            '/api/student/join-section/',
            {'code': code_value},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertEqual(data['detail'], 'Successfully enrolled in section.')
        self.assertEqual(data['course']['code'], 'DSP')
        self.assertEqual(data['year_level'], '2nd Year')
        self.assertEqual(data['section'], 'A')

        # Student profile updated
        self.student.student_profile.refresh_from_db()
        self.assertEqual(self.student.student_profile.course, self.course1)
        self.assertEqual(self.student.student_profile.year_level, '2nd Year')
        self.assertEqual(self.student.student_profile.section, 'A')

        # use_count incremented
        code = SectionEnrollmentCode.objects.get(code=code_value)
        self.assertEqual(code.use_count, 1)

    # ---- admin access -------------------------------------------------------
    def test_admin_can_list_all_codes(self):
        # Teacher 1 creates a code
        client1 = self._auth(self.teacher)
        client1.post('/api/enrollment-codes/', {'course_id': self.course1.id, 'max_uses': 5}, format='json')

        # Teacher 2 creates a code
        client2 = self._auth(self.teacher2)
        client2.post('/api/enrollment-codes/', {'course_id': self.course2.id, 'max_uses': 5}, format='json')

        # Admin lists - should see all codes (admin bypasses OwnedQuerysetMixin)
        admin_client = self._auth(self.admin)
        response = admin_client.get('/api/enrollment-codes/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = items(response)
        self.assertEqual(len(data), 2)

    def test_admin_can_retrieve_any_code(self):
        client1 = self._auth(self.teacher)
        create_resp = client1.post('/api/enrollment-codes/', {'course_id': self.course1.id, 'max_uses': 5}, format='json')
        code_id = create_resp.json()['id']

        admin_client = self._auth(self.admin)
        response = admin_client.get(f'/api/enrollment-codes/{code_id}/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_admin_can_update_any_code(self):
        client1 = self._auth(self.teacher)
        create_resp = client1.post('/api/enrollment-codes/', {'course_id': self.course1.id, 'max_uses': 5}, format='json')
        code_id = create_resp.json()['id']

        admin_client = self._auth(self.admin)
        response = admin_client.patch(
            f'/api/enrollment-codes/{code_id}/',
            {'max_uses': 20},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()['max_uses'], 20)

    def test_admin_can_deactivate_any_code(self):
        client1 = self._auth(self.teacher)
        create_resp = client1.post('/api/enrollment-codes/', {'course_id': self.course1.id, 'max_uses': 5}, format='json')
        code_id = create_resp.json()['id']

        admin_client = self._auth(self.admin)
        response = admin_client.delete(f'/api/enrollment-codes/{code_id}/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        code = SectionEnrollmentCode.objects.get(id=code_id)
        self.assertFalse(code.is_active)
