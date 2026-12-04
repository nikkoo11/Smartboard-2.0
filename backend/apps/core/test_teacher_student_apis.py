"""Tests for teacher courses, student section, and classmates APIs (Phase B).

Run:
    python manage.py test apps.core.test_teacher_student_apis --noinput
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


class TeacherCourseAPITests(TestCase):
    """Teacher course and student listing API behavior."""

    def setUp(self):
        self.client = APIClient()

        # Create approved teachers
        self.teacher1 = User.objects.create_user('teacher1', password=STRONG)
        TeacherProfile.objects.create(user=self.teacher1, approval_status='approved')

        self.teacher2 = User.objects.create_user('teacher2', password=STRONG)
        TeacherProfile.objects.create(user=self.teacher2, approval_status='approved')

        # Create a pending teacher (should not have access)
        self.pending_teacher = User.objects.create_user('pending_teacher', password=STRONG)
        TeacherProfile.objects.create(user=self.pending_teacher, approval_status='pending')

        # Create admin
        self.admin = User.objects.create_superuser('admin_api', password=STRONG)

        # Create students
        self.student1 = User.objects.create_user('student1', password=STRONG)
        StudentProfile.objects.create(user=self.student1, student_id='ST-001')

        self.student2 = User.objects.create_user('student2', password=STRONG)
        StudentProfile.objects.create(user=self.student2, student_id='ST-002')

        self.student3 = User.objects.create_user('student3', password=STRONG)
        StudentProfile.objects.create(user=self.student3, student_id='ST-003')

        # Create courses
        self.course1 = Course.objects.create(
            code='DSP', name='Digital Signal Processing',
            year_level='2nd Year', section='A', schedule='Mon 10:00-12:00')
        self.course2 = Course.objects.create(
            code='MATH', name='Mathematics',
            year_level='3rd Year', section='B', schedule='Tue 14:00-16:00')
        self.course3 = Course.objects.create(
            code='PHYS', name='Physics',
            year_level='1st Year', section='C', schedule='Wed 08:00-10:00')

        # Create teacher-course assignments for testing
        TeacherCourseAssignment.objects.create(
            teacher=self.teacher1, course=self.course1, assigned_by=self.admin, is_active=True)
        TeacherCourseAssignment.objects.create(
            teacher=self.teacher2, course=self.course2, assigned_by=self.admin, is_active=True)
        TeacherCourseAssignment.objects.create(
            teacher=self.teacher2, course=self.course3, assigned_by=self.admin, is_active=True)

    def _auth(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    # ---- teacher courses ----------------------------------------------------
    def test_teacher_lists_courses_with_assignments(self):
        """Teacher sees courses for which they have active assignments."""
        client1 = self._auth(self.teacher1)
        client2 = self._auth(self.teacher2)

        # Teacher1 lists courses (assigned to course1 only)
        response = client1.get('/api/teacher/courses/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = items(response)
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]['code'], 'DSP')

        # Teacher2 lists courses (assigned to course2 and course3)
        response = client2.get('/api/teacher/courses/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = items(response)
        self.assertEqual(len(data), 2)
        course_codes = {c['code'] for c in data}
        self.assertEqual(course_codes, {'MATH', 'PHYS'})

    def test_teacher_course_detail_includes_students_and_codes(self):
        """Course detail includes enrolled students and active enrollment codes."""
        client = self._auth(self.teacher1)
        code_resp = client.post('/api/enrollment-codes/', {'course_id': self.course1.id, 'max_uses': 5}, format='json')
        code_id = code_resp.json()['id']

        # Enroll students
        student_client1 = self._auth(self.student1)
        student_client1.post('/api/student/join-section/', {'code': code_resp.json()['code']}, format='json')

        student_client2 = self._auth(self.student2)
        student_client2.post('/api/student/join-section/', {'code': code_resp.json()['code']}, format='json')

        # Get course detail
        response = client.get(f'/api/teacher/courses/{self.course1.id}/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()

        self.assertEqual(data['code'], 'DSP')
        self.assertEqual(data['enrollment_count'], 2)
        self.assertEqual(len(data['enrolled_students']), 2)
        self.assertEqual(len(data['active_enrollment_codes']), 1)
        self.assertEqual(data['active_enrollment_codes'][0]['id'], code_id)

    def test_teacher_course_students_endpoint(self):
        """Separate students endpoint for a course."""
        client = self._auth(self.teacher1)
        code_resp = client.post('/api/enrollment-codes/', {'course_id': self.course1.id, 'max_uses': 10}, format='json')

        self._auth(self.student1).post('/api/student/join-section/', {'code': code_resp.json()['code']}, format='json')
        self._auth(self.student2).post('/api/student/join-section/', {'code': code_resp.json()['code']}, format='json')

        response = client.get(f'/api/teacher/courses/{self.course1.id}/students/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertEqual(data['course']['code'], 'DSP')
        self.assertEqual(len(data['students']), 2)
        self.assertEqual(data['count'], 2)

    def test_teacher_cannot_access_unauthorized_course(self):
        """Teacher cannot access course they have no enrollment codes for."""
        # Teacher1 has code for course1 only
        client1 = self._auth(self.teacher1)
        client1.post('/api/enrollment-codes/', {'course_id': self.course1.id, 'max_uses': 10}, format='json')

        # Try to access course2 (no codes)
        response = client1.get(f'/api/teacher/courses/{self.course2.id}/')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        response = client1.get(f'/api/teacher/courses/{self.course2.id}/students/')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_pending_teacher_cannot_access(self):
        """Pending teachers cannot access teacher course endpoints."""
        client = self._auth(self.pending_teacher)
        response = client.get('/api/teacher/courses/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_student_cannot_access_teacher_endpoints(self):
        """Students cannot access teacher course endpoints."""
        client = self._auth(self.student1)
        response = client.get('/api/teacher/courses/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_anonymous_cannot_access(self):
        """Anonymous users cannot access teacher course endpoints."""
        client = APIClient()
        response = client.get('/api/teacher/courses/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_can_access_all_courses(self):
        """Admin can see all courses regardless of enrollment codes."""
        client1 = self._auth(self.teacher1)
        client1.post('/api/enrollment-codes/', {'course_id': self.course1.id, 'max_uses': 10}, format='json')

        client2 = self._auth(self.teacher2)
        client2.post('/api/enrollment-codes/', {'course_id': self.course2.id, 'max_uses': 10}, format='json')

        # Admin has no enrollment codes but should see all courses
        admin_client = self._auth(self.admin)
        response = admin_client.get('/api/teacher/courses/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = items(response)
        # Admin sees all 3 courses
        self.assertEqual(len(data), 3)
        course_codes = {c['code'] for c in data}
        self.assertEqual(course_codes, {'DSP', 'MATH', 'PHYS'})

    # ---- student section info -----------------------------------------------
    def test_student_gets_own_section_info(self):
        """Student can retrieve their own section information."""
        client = self._auth(self.teacher1)
        code_resp = client.post('/api/enrollment-codes/', {'course_id': self.course1.id, 'max_uses': 10}, format='json')

        student_client = self._auth(self.student1)
        student_client.post('/api/student/join-section/', {'code': code_resp.json()['code']}, format='json')

        response = student_client.get('/api/student/section/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertTrue(data['is_enrolled'])
        self.assertEqual(data['course']['code'], 'DSP')
        self.assertEqual(data['course']['section'], 'A')
        self.assertEqual(data['course']['year_level'], '2nd Year')
        self.assertEqual(data['student']['section'], 'A')
        self.assertEqual(data['student']['year_level'], '2nd Year')
        self.assertEqual(data['student']['student_id'], self.student1.student_profile.student_id)

    def test_student_not_enrolled_returns_clear_response(self):
        """Student without enrollment gets clear response."""
        student_client = self._auth(self.student1)  # Not enrolled yet

        response = student_client.get('/api/student/section/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertFalse(data['is_enrolled'])
        self.assertIsNone(data['course'])
        # Student info is still returned even when not enrolled
        self.assertIsNotNone(data['student'])
        self.assertEqual(data['student']['student_id'], self.student1.student_profile.student_id)

    def test_teacher_cannot_access_student_section(self):
        """Teachers cannot access student section endpoint."""
        client = self._auth(self.teacher1)
        response = client.get('/api/student/section/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_cannot_access_student_section(self):
        """Admins cannot access student section endpoint."""
        client = self._auth(self.admin)
        response = client.get('/api/student/section/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_anonymous_cannot_access_student_section(self):
        client = APIClient()
        response = client.get('/api/student/section/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    # ---- student classmates -------------------------------------------------
    def test_student_sees_classmates_in_same_course(self):
        """Student sees classmates enrolled in the same course."""
        client = self._auth(self.teacher1)
        code_resp = client.post('/api/enrollment-codes/', {'course_id': self.course1.id, 'max_uses': 10}, format='json')
        code = code_resp.json()['code']

        self._auth(self.student1).post('/api/student/join-section/', {'code': code}, format='json')
        self._auth(self.student2).post('/api/student/join-section/', {'code': code}, format='json')
        self._auth(self.student3).post('/api/student/join-section/', {'code': code}, format='json')

        # Student1 checks classmates
        response = self._auth(self.student1).get('/api/student/section/classmates/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertEqual(data['course']['code'], 'DSP')
        self.assertEqual(len(data['classmates']), 2)  # student2 and student3
        self.assertEqual(data['count'], 2)
        # Should not include self
        classmate_ids = {c['user_id'] for c in data['classmates']}
        self.assertNotIn(self.student1.id, classmate_ids)
        self.assertIn(self.student2.id, classmate_ids)
        self.assertIn(self.student3.id, classmate_ids)

    def test_student_cannot_see_classmates_from_other_course(self):
        """Student only sees classmates from their own course."""
        client1 = self._auth(self.teacher1)
        code1 = client1.post('/api/enrollment-codes/', {'course_id': self.course1.id, 'max_uses': 10}, format='json').json()['code']

        client2 = self._auth(self.teacher2)
        code2 = client2.post('/api/enrollment-codes/', {'course_id': self.course2.id, 'max_uses': 10}, format='json').json()['code']

        self._auth(self.student1).post('/api/student/join-section/', {'code': code1}, format='json')
        self._auth(self.student2).post('/api/student/join-section/', {'code': code2}, format='json')
        self._auth(self.student3).post('/api/student/join-section/', {'code': code2}, format='json')

        # Student1 (course1) should see no classmates (alone in course1)
        response = self._auth(self.student1).get('/api/student/section/classmates/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertEqual(data['count'], 0)

        # Student2 (course2) should see student3
        response = self._auth(self.student2).get('/api/student/section/classmates/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertEqual(data['count'], 1)
        self.assertEqual(data['classmates'][0]['user_id'], self.student3.id)

    def test_student_not_enrolled_classmates_returns_empty(self):
        """Student not enrolled gets empty classmates list with clear message."""
        student_client = self._auth(self.student1)  # Not enrolled

        response = student_client.get('/api/student/section/classmates/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertIsNone(data['course'])
        self.assertEqual(data['classmates'], [])
        self.assertEqual(data['count'], 0)

    def test_classmates_dont_expose_sensitive_fields(self):
        """Classmate list doesn't expose passwords or sensitive fields."""
        client = self._auth(self.teacher1)
        code_resp = client.post('/api/enrollment-codes/', {'course_id': self.course1.id, 'max_uses': 10}, format='json')

        self._auth(self.student1).post('/api/student/join-section/', {'code': code_resp.json()['code']}, format='json')
        self._auth(self.student2).post('/api/student/join-section/', {'code': code_resp.json()['code']}, format='json')

        response = self._auth(self.student1).get('/api/student/section/classmates/')
        classmate = response.json()['classmates'][0]

        # Check only safe fields are present
        allowed_fields = {'user_id', 'username', 'full_name', 'email',
                          'student_id', 'program', 'year_level', 'section'}
        for field in classmate.keys():
            self.assertIn(field, allowed_fields, f'Unexpected field: {field}')

        # Ensure no password field
        self.assertNotIn('password', classmate)

    def test_teacher_cannot_access_classmates(self):
        """Teachers cannot access student classmates endpoint."""
        client = self._auth(self.teacher1)
        response = client.get('/api/student/section/classmates/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class StudentEnrollmentIntegrationTests(TestCase):
    """Integration tests ensuring existing enrollment still works."""

    def setUp(self):
        self.client = APIClient()
        self.teacher = User.objects.create_user('int_teacher', password=STRONG)
        TeacherProfile.objects.create(user=self.teacher, approval_status='approved')
        self.student = User.objects.create_user('int_student', password=STRONG)
        StudentProfile.objects.create(user=self.student, student_id='ST-INT-001')
        self.course = Course.objects.create(code='INT', name='Integration Course',
                                            year_level='4th Year', section='Z')
        # Create admin and assignment
        self.admin = User.objects.create_superuser('int_admin', password=STRONG)
        TeacherCourseAssignment.objects.create(
            teacher=self.teacher, course=self.course, assigned_by=self.admin, is_active=True)

    def _auth(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    def test_full_flow_enrollment_to_section_info(self):
        """Full flow: create code -> student enrolls -> student sees section + classmates."""
        teacher_client = self._auth(self.teacher)
        code_resp = teacher_client.post('/api/enrollment-codes/', {'course_id': self.course.id, 'max_uses': 5}, format='json')
        code = code_resp.json()['code']

        student_client = self._auth(self.student)
        enroll_resp = student_client.post('/api/student/join-section/', {'code': code}, format='json')
        self.assertEqual(enroll_resp.status_code, status.HTTP_200_OK)

        # Check section info
        section_resp = student_client.get('/api/student/section/')
        self.assertEqual(section_resp.status_code, status.HTTP_200_OK)
        self.assertTrue(section_resp.json()['is_enrolled'])

        # Check classmates (empty since only one student)
        classmates_resp = student_client.get('/api/student/section/classmates/')
        self.assertEqual(classmates_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(classmates_resp.json()['count'], 0)

        # Teacher sees student
        course_resp = teacher_client.get(f'/api/teacher/courses/{self.course.id}/')
        self.assertEqual(course_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(course_resp.json()['enrollment_count'], 1)
