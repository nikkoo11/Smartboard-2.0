"""Tests for admin-only teacher account management.

Put this file in backend/apps/core/ and run:
    python manage.py test apps.core.test_teachers --noinput
"""
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient, APITestCase

STRONG = 'Classroom-Pass-2026!'
STRONG_2 = 'Another-Pass-2026!'


def items(response):
    data = response.json()
    return data['results'] if isinstance(data, dict) and 'results' in data else data


class TeacherManagementTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.admin = User.objects.create_superuser('admin1', password=STRONG)
        cls.teacher = User.objects.create_user('teacher1', password=STRONG)

    def _create(self, username='newteacher', password=STRONG, **extra):
        payload = {'username': username, 'password': password,
                   'first_name': 'Ana', 'last_name': 'Cruz', 'email': 'ana@example.com'}
        payload.update(extra)
        return self.client.post('/api/teachers/', payload, format='json')

    # ---- who may use the endpoints -----------------------------------------
    def test_anonymous_is_blocked(self):
        self.assertIn(self.client.get('/api/teachers/').status_code, (401, 403))

    def test_teacher_cannot_list_or_create_teachers(self):
        self.client.force_authenticate(self.teacher)
        self.assertEqual(self.client.get('/api/teachers/').status_code, 403)
        self.assertEqual(self._create().status_code, 403)

    def test_teacher_cannot_change_another_account_or_password(self):
        self.client.force_authenticate(self.teacher)
        url = '/api/teachers/%d/' % self.teacher.id
        self.assertEqual(self.client.patch(url, {'is_active': False}, format='json').status_code, 403)
        self.assertEqual(
            self.client.post(url + 'set-password/', {'password': STRONG_2}, format='json').status_code, 403)

    # ---- admin creates and lists teachers ------------------------------------
    def test_admin_creates_teacher_who_can_log_in(self):
        self.client.force_authenticate(self.admin)
        response = self._create()
        self.assertEqual(response.status_code, 201)
        self.assertNotIn('password', response.json())
        user = get_user_model().objects.get(username='newteacher')
        self.assertFalse(user.is_superuser)
        self.assertFalse(user.is_staff)
        self.assertNotEqual(user.password, STRONG)  # stored hashed
        self.assertTrue(APIClient().login(username='newteacher', password=STRONG))

    def test_admin_cannot_create_another_admin_through_the_api(self):
        self.client.force_authenticate(self.admin)
        response = self._create(username='sneaky', is_superuser=True, is_staff=True)
        self.assertEqual(response.status_code, 201)
        user = get_user_model().objects.get(username='sneaky')
        self.assertFalse(user.is_superuser)
        self.assertFalse(user.is_staff)

    def test_duplicate_username_is_rejected(self):
        self.client.force_authenticate(self.admin)
        self.assertEqual(self._create(username='teacher1').status_code, 400)

    def test_password_is_required_and_must_be_strong(self):
        self.client.force_authenticate(self.admin)
        self.assertEqual(self._create(username='nopass', password='').status_code, 400)
        self.assertEqual(self._create(username='weakpass', password='abc').status_code, 400)

    def test_list_shows_teachers_only_and_never_passwords(self):
        self.client.force_authenticate(self.admin)
        response = self.client.get('/api/teachers/')
        self.assertEqual(response.status_code, 200)
        rows = items(response)
        names = [r['username'] for r in rows]
        self.assertIn('teacher1', names)
        self.assertNotIn('admin1', names)
        for row in rows:
            self.assertNotIn('password', row)

    # ---- activate / deactivate ----------------------------------------------
    def test_deactivated_teacher_cannot_log_in(self):
        self.client.force_authenticate(self.admin)
        url = '/api/teachers/%d/' % self.teacher.id
        self.assertEqual(self.client.patch(url, {'is_active': False}, format='json').status_code, 200)
        self.assertFalse(APIClient().login(username='teacher1', password=STRONG))
        self.assertEqual(self.client.patch(url, {'is_active': True}, format='json').status_code, 200)
        self.assertTrue(APIClient().login(username='teacher1', password=STRONG))

    def test_admin_account_is_not_reachable_here(self):
        self.client.force_authenticate(self.admin)
        url = '/api/teachers/%d/' % self.admin.id
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.patch(url, {'is_active': False}, format='json').status_code, 404)

    def test_teachers_cannot_be_deleted(self):
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.delete('/api/teachers/%d/' % self.teacher.id).status_code, 405)

    def test_password_cannot_be_changed_through_patch(self):
        self.client.force_authenticate(self.admin)
        url = '/api/teachers/%d/' % self.teacher.id
        self.assertEqual(self.client.patch(url, {'password': STRONG_2}, format='json').status_code, 400)

    # ---- password reset ------------------------------------------------------
    def test_admin_sets_new_password(self):
        self.client.force_authenticate(self.admin)
        url = '/api/teachers/%d/set-password/' % self.teacher.id
        self.assertEqual(self.client.post(url, {'password': STRONG_2}, format='json').status_code, 200)
        self.assertFalse(APIClient().login(username='teacher1', password=STRONG))
        self.assertTrue(APIClient().login(username='teacher1', password=STRONG_2))

    def test_set_password_rejects_empty_and_weak_passwords(self):
        self.client.force_authenticate(self.admin)
        url = '/api/teachers/%d/set-password/' % self.teacher.id
        self.assertEqual(self.client.post(url, {'password': ''}, format='json').status_code, 400)
        self.assertEqual(self.client.post(url, {'password': 'abc'}, format='json').status_code, 400)
        self.assertTrue(APIClient().login(username='teacher1', password=STRONG))