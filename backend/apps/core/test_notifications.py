"""Tests for Notification model and API (Stage 4C-2, Stage 4D-6A).

Run:
    python manage.py test apps.core.test_notifications --noinput
"""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
import time

from apps.core.models import Notification

User = get_user_model()


class NotificationModelTests(TestCase):
    """Notification model behavior."""

    def test_create_notification(self):
        recipient = User.objects.create_user('alice', password='pw-test-123')
        actor = User.objects.create_user('bob', password='pw-test-123')
        notification = Notification.objects.create(
            recipient=recipient,
            actor=actor,
            verb='registered',
            description='A new teacher has registered.',
        )
        self.assertEqual(notification.recipient, recipient)
        self.assertEqual(notification.actor, actor)
        self.assertEqual(notification.verb, 'registered')
        self.assertEqual(notification.description, 'A new teacher has registered.')
        self.assertFalse(notification.read)
        self.assertIsNotNone(notification.created_at)

    def test_nullable_actor(self):
        """System-generated notifications may have a null actor."""
        recipient = User.objects.create_user('alice', password='pw-test-123')
        notification = Notification.objects.create(
            recipient=recipient,
            actor=None,
            verb='system_maintenance',
            description='System will be down for maintenance.',
        )
        self.assertIsNone(notification.actor)
        self.assertEqual(notification.verb, 'system_maintenance')

    def test_default_read_is_false(self):
        recipient = User.objects.create_user('alice', password='pw-test-123')
        notification = Notification.objects.create(
            recipient=recipient,
            verb='registered',
            description='A new teacher has registered.',
        )
        self.assertFalse(notification.read)

    def test_mark_as_read(self):
        recipient = User.objects.create_user('alice', password='pw-test-123')
        notification = Notification.objects.create(
            recipient=recipient,
            verb='registered',
            description='A new teacher has registered.',
        )
        notification.read = True
        notification.save()
        notification.refresh_from_db()
        self.assertTrue(notification.read)

    def test_created_at_timestamp(self):
        recipient = User.objects.create_user('alice', password='pw-test-123')
        before = timezone.now()
        notification = Notification.objects.create(
            recipient=recipient,
            verb='registered',
            description='A new teacher has registered.',
        )
        after = timezone.now()
        self.assertTrue(before <= notification.created_at <= after)

    def test_multiple_notifications_for_one_recipient(self):
        recipient = User.objects.create_user('alice', password='pw-test-123')
        n1 = Notification.objects.create(
            recipient=recipient, verb='registered',
            description='First notification.',
        )
        n2 = Notification.objects.create(
            recipient=recipient, verb='approved',
            description='Second notification.',
        )
        notifications = Notification.objects.filter(recipient=recipient)
        self.assertEqual(notifications.count(), 2)
        self.assertIn(n1, notifications)
        self.assertIn(n2, notifications)

    def test_notifications_for_different_users_remain_separate(self):
        alice = User.objects.create_user('alice', password='pw-test-123')
        bob = User.objects.create_user('bob', password='pw-test-123')
        Notification.objects.create(
            recipient=alice, verb='registered',
            description='Alice notification.',
        )
        Notification.objects.create(
            recipient=bob, verb='registered',
            description='Bob notification.',
        )
        alice_notifications = Notification.objects.filter(recipient=alice)
        bob_notifications = Notification.objects.filter(recipient=bob)
        self.assertEqual(alice_notifications.count(), 1)
        self.assertEqual(bob_notifications.count(), 1)
        self.assertEqual(alice_notifications.first().description, 'Alice notification.')
        self.assertEqual(bob_notifications.first().description, 'Bob notification.')

    def test_recipient_cannot_see_another_users_notifications(self):
        alice = User.objects.create_user('alice', password='pw-test-123')
        bob = User.objects.create_user('bob', password='pw-test-123')
        Notification.objects.create(
            recipient=bob, verb='registered',
            description='Bob private notification.',
        )
        alice_notifications = Notification.objects.filter(recipient=alice)
        self.assertEqual(alice_notifications.count(), 0)

    def test_ordering_is_most_recent_first(self):
        recipient = User.objects.create_user('alice', password='pw-test-123')
        n1 = Notification.objects.create(
            recipient=recipient, verb='first',
            description='Older notification.',
        )
        time.sleep(0.01)
        n2 = Notification.objects.create(
            recipient=recipient, verb='second',
            description='Newer notification.',
        )
        notifications = Notification.objects.filter(recipient=recipient)
        self.assertEqual(notifications.first(), n2)
        self.assertEqual(notifications.last(), n1)


class NotificationAPITests(TestCase):
    """Tests for the Notification REST API (Stage 4D-6A)."""

    def setUp(self):
        self.client = APIClient()
        self.alice = User.objects.create_user('alice', password='pw-test-123')
        self.bob = User.objects.create_user('bob', password='pw-test-123')

        # Create notifications for alice
        self.n_alice_1 = Notification.objects.create(
            recipient=self.alice, actor=self.bob,
            verb='registered', description='First notification.',
        )
        self.n_alice_2 = Notification.objects.create(
            recipient=self.alice, actor=self.bob,
            verb='approved', description='Second notification.',
            read=True,
        )
        # Create a notification for bob (should not be visible to alice)
        self.n_bob = Notification.objects.create(
            recipient=self.bob, actor=self.alice,
            verb='registered', description='Bob notification.',
        )

    def _authenticate(self, user):
        self.client.force_authenticate(user)

    def test_anonymous_cannot_list(self):
        response = self.client.get('/api/notifications/')
        self.assertEqual(response.status_code, 403)

    def test_anonymous_cannot_get_unread_count(self):
        response = self.client.get('/api/notifications/unread-count/')
        self.assertEqual(response.status_code, 403)

    def test_anonymous_cannot_mark_read(self):
        response = self.client.post(
            f'/api/notifications/{self.n_alice_1.id}/mark-read/'
        )
        self.assertEqual(response.status_code, 403)

    def test_anonymous_cannot_mark_all_read(self):
        response = self.client.post('/api/notifications/mark-all-read/')
        self.assertEqual(response.status_code, 403)

    def test_list_returns_only_own_notifications(self):
        self._authenticate(self.alice)
        response = self.client.get('/api/notifications/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        results = data['results'] if 'results' in data else data
        ids = {n['id'] for n in results}
        self.assertIn(self.n_alice_1.id, ids)
        self.assertIn(self.n_alice_2.id, ids)
        self.assertNotIn(self.n_bob.id, ids)

    def test_list_newest_first(self):
        self._authenticate(self.alice)
        response = self.client.get('/api/notifications/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        results = data['results'] if 'results' in data else data
        self.assertEqual(len(results), 2)
        # Newest notification (n_alice_2) should appear first
        self.assertEqual(results[0]['description'], 'Second notification.')
        self.assertEqual(results[1]['description'], 'First notification.')

    def test_list_empty_for_user_with_no_notifications(self):
        carol = User.objects.create_user('carol', password='pw-test-123')
        self._authenticate(carol)
        response = self.client.get('/api/notifications/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        results = data['results'] if 'results' in data else data
        self.assertEqual(len(results), 0)

    def test_list_fields(self):
        self._authenticate(self.alice)
        response = self.client.get('/api/notifications/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        results = data['results'] if 'results' in data else data
        n = results[0]
        self.assertIn('id', n)
        self.assertIn('actor', n)
        self.assertIn('actor_username', n)
        self.assertIn('verb', n)
        self.assertIn('description', n)
        self.assertIn('read', n)
        self.assertIn('created_at', n)
        self.assertNotIn('recipient', n)

    def test_unread_count_excludes_read(self):
        self._authenticate(self.alice)
        response = self.client.get('/api/notifications/unread-count/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['unread_count'], 1)

    def test_unread_count_zero_when_all_read(self):
        Notification.objects.filter(recipient=self.alice).update(read=True)
        self._authenticate(self.alice)
        response = self.client.get('/api/notifications/unread-count/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['unread_count'], 0)

    def test_unread_count_excludes_other_user(self):
        self._authenticate(self.bob)
        response = self.client.get('/api/notifications/unread-count/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['unread_count'], 1)

    def test_mark_read_owner(self):
        self._authenticate(self.alice)
        self.n_alice_1.refresh_from_db()
        self.assertFalse(self.n_alice_1.read)
        response = self.client.post(
            f'/api/notifications/{self.n_alice_1.id}/mark-read/'
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['detail'], 'Notification marked as read.')
        self.assertEqual(data['updated_count'], 1)
        self.n_alice_1.refresh_from_db()
        self.assertTrue(self.n_alice_1.read)

    def test_mark_read_idempotent(self):
        self._authenticate(self.alice)
        # First mark (unread -> read)
        response1 = self.client.post(
            f'/api/notifications/{self.n_alice_1.id}/mark-read/'
        )
        self.assertEqual(response1.json()['updated_count'], 1)
        # Second mark (already read): update() still matches 1 row, state unchanged
        response2 = self.client.post(
            f'/api/notifications/{self.n_alice_1.id}/mark-read/'
        )
        self.assertEqual(response2.status_code, 200)
        self.assertEqual(response2.json()['updated_count'], 1)
        self.n_alice_1.refresh_from_db()
        self.assertTrue(self.n_alice_1.read)

    def test_mark_read_other_user_notification(self):
        self._authenticate(self.alice)
        # Try to mark bob's notification
        response = self.client.post(
            f'/api/notifications/{self.n_bob.id}/mark-read/'
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['updated_count'], 0)
        # Bob's notification should still be unread
        self.n_bob.refresh_from_db()
        self.assertFalse(self.n_bob.read)

    def test_mark_read_nonexistent_id(self):
        self._authenticate(self.alice)
        response = self.client.post('/api/notifications/99999/mark-read/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['updated_count'], 0)

    def test_mark_all_read_updates_only_own(self):
        self._authenticate(self.alice)
        response = self.client.post('/api/notifications/mark-all-read/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['detail'], 'All notifications marked as read.')
        self.assertEqual(data['updated_count'], 1)  # only n_alice_1 is unread
        # Alice's notifications should all be read now
        self.assertFalse(
            Notification.objects.filter(recipient=self.alice, read=False).exists()
        )
        # Bob's notification should be unchanged
        self.n_bob.refresh_from_db()
        self.assertFalse(self.n_bob.read)

    def test_mark_all_read_idempotent(self):
        self._authenticate(self.alice)
        # First mark all
        response1 = self.client.post('/api/notifications/mark-all-read/')
        self.assertEqual(response1.json()['updated_count'], 1)
        # Second mark all (nothing left to mark)
        response2 = self.client.post('/api/notifications/mark-all-read/')
        self.assertEqual(response2.status_code, 200)
        self.assertEqual(response2.json()['updated_count'], 0)

    def test_mark_all_read_empty(self):
        carol = User.objects.create_user('carol', password='pw-test-123')
        self._authenticate(carol)
        response = self.client.post('/api/notifications/mark-all-read/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['updated_count'], 0)
