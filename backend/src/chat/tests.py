from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from pets.models import UserBlock
from pets.models import Notification
from .models import Conversation, Message

User = get_user_model()


class DirectMessagingTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user(username="alice", password="StrongPass123!")
        self.bob = User.objects.create_user(username="bob", password="StrongPass123!")
        self.eve = User.objects.create_user(username="eve", password="StrongPass123!")

    def test_profile_message_link_creates_private_conversation(self):
        self.client.force_login(self.alice)
        response = self.client.get(reverse("chat:chat_start", args=[self.bob.username]))
        conversation = Conversation.objects.get()
        self.assertRedirects(response, reverse("chat:chat_conversation", args=[conversation.pk]))
        self.assertEqual({conversation.user_one_id, conversation.user_two_id}, {self.alice.pk, self.bob.pk})

    def test_only_participants_can_open_conversation(self):
        conversation = Conversation.objects.create(user_one=self.alice, user_two=self.bob)
        self.client.force_login(self.eve)
        response = self.client.get(reverse("chat:chat_conversation", args=[conversation.pk]))
        self.assertEqual(response.status_code, 404)

    def test_user_can_send_message_and_other_user_can_read_it(self):
        conversation = Conversation.objects.create(user_one=self.alice, user_two=self.bob)
        self.client.force_login(self.alice)
        response = self.client.post(reverse("chat:chat_conversation", args=[conversation.pk]), {"body": "Merhaba Bob!"})
        self.assertRedirects(response, reverse("chat:chat_conversation", args=[conversation.pk]))
        self.assertEqual(Message.objects.get().body, "Merhaba Bob!")
        self.client.force_login(self.bob)
        response = self.client.get(reverse("chat:chat_conversation", args=[conversation.pk]))
        self.assertContains(response, "Merhaba Bob!")
        self.assertIsNotNone(Message.objects.get().read_at)

    def test_blocked_users_cannot_start_or_continue_chat(self):
        UserBlock.objects.create(blocker=self.alice, blocked=self.bob)
        self.client.force_login(self.alice)
        response = self.client.get(reverse("chat:chat_start", args=[self.bob.username]))
        self.assertEqual(response.status_code, 404)
        conversation = Conversation.objects.create(user_one=self.alice, user_two=self.bob)
        response = self.client.get(reverse("chat:chat_conversation", args=[conversation.pk]))
        self.assertEqual(response.status_code, 404)

    def test_sending_message_creates_notification_for_recipient(self):
        conversation = Conversation.objects.create(user_one=self.alice, user_two=self.bob)
        self.client.force_login(self.alice)

        response = self.client.post(
            reverse("chat:chat_conversation", args=[conversation.pk]),
            {"body": "Yeni mesaj bildirimi"},
        )

        self.assertRedirects(response, reverse("chat:chat_conversation", args=[conversation.pk]))
        notification = Notification.objects.get(recipient=self.bob)
        self.assertEqual(notification.actor, self.alice)
        self.assertEqual(notification.notification_type, Notification.TYPE_MESSAGE)
        self.assertIsNone(notification.read_at)

    def test_message_notification_opens_the_conversation(self):
        conversation = Conversation.objects.create(user_one=self.alice, user_two=self.bob)
        notification = Notification.objects.create(
            recipient=self.bob,
            actor=self.alice,
            notification_type=Notification.TYPE_MESSAGE,
        )
        self.client.force_login(self.bob)

        response = self.client.get(reverse("open_notification", args=[notification.pk]))

        self.assertRedirects(response, reverse("chat:chat_conversation", args=[conversation.pk]))
        notification.refresh_from_db()
        self.assertIsNotNone(notification.read_at)

    def test_blank_message_is_not_saved(self):
        conversation = Conversation.objects.create(user_one=self.alice, user_two=self.bob)
        self.client.force_login(self.alice)
        self.client.post(reverse("chat:chat_conversation", args=[conversation.pk]), {"body": "   "})
        self.assertEqual(Message.objects.count(), 0)
