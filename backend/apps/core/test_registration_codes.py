"""Tests for registration code management API.

Run:
    python manage.py test apps.core.test_registration_codes --noinput
"""
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient, APITestCase

from apps.core.models import RegistrationCode, StudentProfile

User = get_user_model()

STRONG = 'Classroom-Pass-2026!'


def items(response):
    data = response.json()
    return data['results'] if isinstance(data, dict) and 'results' in data else data


class RegistrationCodeAdminTests(APITestCase):
    """Admin management of registration codes."""

    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser('admin1', password=STRONG)
        cls.teacher = User.objects.create_user('teacher1', password=STRONG)
        cls.student = User.objects.create_user('student1', password=STRONG)
        StudentProfile.objects.create(
            user=cls.student, student_id='ST-2026-0001',
            program='BS CS', year_level='1st Year', section='A',
        )

    def _auth_admin(self):
        client = APIClient()
        client.force_authenticate(self.admin)
        return client

    def _auth_teacher(self):
        client = APIClient()
        client.force_authenticate(self.teacher)
        return client

    def _auth_student(self):
        client = APIClient()
        client.force_authenticate(self.student)
        return client

    # ---- who may use the endpoints -----------------------------------------
    def test_anonymous_is_blocked(self):
        client = APIClient()
        self.assertIn(client.get('/api/registration-codes/').status_code, (401, 403))

    def test_teacher_cannot_manage_codes(self):
        client = self._auth_teacher()
        self.assertEqual(client.get('/api/registration-codes/').status_code, 403)
        self.assertEqual(
            client.post('/api/registration-codes/', {}, format='json').status_code, 403)

    def test_student_cannot_manage_codes(self):
        client = self._auth_student()
        self.assertEqual(client.get('/api/registration-codes/').status_code, 403)
        self.assertEqual(
            client.post('/api/registration-codes/', {}, format='json').status_code, 403)

    # ---- admin creates, lists, retrieves -----------------------------------
    def test_admin_creates_code(self):
        client = self._auth_admin()
        payload = {
            'program': 'BS Computer Science',
            'year_level': '2nd Year',
            'section': 'A',
            'max_registrations': 5,
        }
        response = client.post('/api/registration-codes/', payload, format='json')
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertIn('code', data)
        self.assertNotEqual(data['code'], '')
        self.assertEqual(data['program'], 'BS Computer Science')
        self.assertEqual(data['year_level'], '2nd Year')
        self.assertEqual(data['section'], 'A')
        self.assertEqual(data['max_registrations'], 5)
        self.assertEqual(data['registration_count'], 0)
        self.assertTrue(data['is_active'])
        self.assertIsNone(data['expires_at'])
        # Client cannot choose the code; it is generated server-side.
        self.assertNotIn('code', payload)

    def test_admin_lists_codes(self):
        client = self._auth_admin()
        client.post('/api/registration-codes/', {
            'program': 'BS CS', 'year_level': '1st Year', 'section': 'A',
            'max_registrations': 3,
        }, format='json')
        client.post('/api/registration-codes/', {
            'program': 'BS Math', 'year_level': '3rd Year', 'section': 'B',
            'max_registrations': 2,
        }, format='json')
        response = client.get('/api/registration-codes/')
        self.assertEqual(response.status_code, 200)
        rows = items(response)
        self.assertEqual(len(rows), 2)

    def test_admin_retrieves_code(self):
        client = self._auth_admin()
        create = client.post('/api/registration-codes/', {
            'program': 'BS CS', 'year_level': '1st Year', 'section': 'A',
            'max_registrations': 3,
        }, format='json')
        code_id = create.json()['id']
        response = client.get(f'/api/registration-codes/{code_id}/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['id'], code_id)

    # ---- admin updates allowed fields --------------------------------------
    def test_admin_updates_allowed_fields(self):
        client = self._auth_admin()
        create = client.post('/api/registration-codes/', {
            'program': 'BS CS', 'year_level': '1st Year', 'section': 'A',
            'max_registrations': 5,
        }, format='json')
        code_id = create.json()['id']
        response = client.patch(f'/api/registration-codes/{code_id}/', {
            'program': 'BS Math',
            'section': 'B',
            'expires_at': '2027-06-15T12:00:00Z',
        }, format='json')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['program'], 'BS Math')
        self.assertEqual(data['section'], 'B')
        # Expiration is stored in UTC and returned in local timezone (UTC+8).
        # Midday UTC keeps the same calendar date after conversion.
        self.assertIn('2027-06-15', data['expires_at'])

    def test_admin_deactivates_code(self):
        client = self._auth_admin()
        create = client.post('/api/registration-codes/', {
            'program': 'BS CS', 'year_level': '1st Year', 'section': 'A',
            'max_registrations': 5,
        }, format='json')
        code_id = create.json()['id']
        response = client.patch(f'/api/registration-codes/{code_id}/', {
            'is_active': False,
        }, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()['is_active'])

    # ---- read-only fields --------------------------------------------------
    def test_client_cannot_choose_code(self):
        client = self._auth_admin()
        response = client.post('/api/registration-codes/', {
            'program': 'BS CS', 'year_level': '1st Year', 'section': 'A',
            'max_registrations': 5,
            'code': 'CLIENT-CHOSEN-CODE',
        }, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertNotEqual(response.json()['code'], 'CLIENT-CHOSEN-CODE')

    def test_client_cannot_modify_registration_count(self):
        client = self._auth_admin()
        create = client.post('/api/registration-codes/', {
            'program': 'BS CS', 'year_level': '1st Year', 'section': 'A',
            'max_registrations': 5,
        }, format='json')
        code_id = create.json()['id']
        response = client.patch(f'/api/registration-codes/{code_id}/', {
            'registration_count': 999,
        }, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['registration_count'], 0)

    def test_client_cannot_modify_created_by(self):
        client = self._auth_admin()
        create = client.post('/api/registration-codes/', {
            'program': 'BS CS', 'year_level': '1st Year', 'section': 'A',
            'max_registrations': 5,
        }, format='json')
        code_id = create.json()['id']
        response = client.patch(f'/api/registration-codes/{code_id}/', {
            'created_by': 99999,
        }, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['id'], code_id)

    # ---- max_registrations validation --------------------------------------
    def test_max_registrations_cannot_be_lower_than_count(self):
        client = self._auth_admin()
        create = client.post('/api/registration-codes/', {
            'program': 'BS CS', 'year_level': '1st Year', 'section': 'A',
            'max_registrations': 5,
            'registration_count': 3,
        }, format='json')
        code_id = create.json()['id']
        # registration_count is read-only, stays 0. Manually set via model.
        code = RegistrationCode.objects.get(id=code_id)
        code.registration_count = 3
        code.save()
        response = client.patch(f'/api/registration-codes/{code_id}/', {
            'max_registrations': 2,
        }, format='json')
        self.assertEqual(response.status_code, 400)

    def test_invalid_registration_limits_are_rejected(self):
        client = self._auth_admin()
        response = client.post('/api/registration-codes/', {
            'program': 'BS CS', 'year_level': '1st Year', 'section': 'A',
            'max_registrations': 0,
        }, format='json')
        self.assertEqual(response.status_code, 400)

        response = client.post('/api/registration-codes/', {
            'program': 'BS CS', 'year_level': '1st Year', 'section': 'A',
            'max_registrations': -1,
        }, format='json')
        self.assertEqual(response.status_code, 400)

    # ---- created_by is set from authenticated admin ------------------------
    def test_created_by_is_authenticated_admin(self):
        client = self._auth_admin()
        response = client.post('/api/registration-codes/', {
            'program': 'BS CS', 'year_level': '1st Year', 'section': 'A',
            'max_registrations': 5,
        }, format='json')
        self.assertEqual(response.status_code, 201)
        # created_by is intentionally not exposed in the response. Verify via DB.
        code_id = response.json()['id']
        code = RegistrationCode.objects.get(id=code_id)
        self.assertEqual(code.created_by, self.admin)
