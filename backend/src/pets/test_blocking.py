from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from pets.models import Follow, Pet, Post, UserBlock

User = get_user_model()


class UserBlockingTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user(username="alice", password="Safe-test-password-123")
        self.bob = User.objects.create_user(username="bob", password="Safe-test-password-123")
        self.pet = Pet.objects.create(owner=self.bob, name="Misket", species="cat", is_public=True)
        self.post = Post.objects.create(author=self.bob, caption="Hello from Misket")
        Follow.objects.create(follower=self.alice, following=self.bob)
        Follow.objects.create(follower=self.bob, following=self.alice)
        self.client.force_login(self.alice)

    def test_block_removes_follows_and_hides_profile_and_post(self):
        response = self.client.post(reverse("toggle_block", args=[self.bob.username]))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("user_profile", args=[self.alice.username]))
        self.assertTrue(UserBlock.objects.filter(blocker=self.alice, blocked=self.bob).exists())
        self.assertFalse(Follow.objects.filter(
            follower__in=[self.alice, self.bob],
            following__in=[self.alice, self.bob],
        ).exists())
        self.assertEqual(self.client.get(reverse("user_profile", args=[self.bob.username])).status_code, 404)
        self.assertEqual(self.client.get(reverse("post_detail", args=[self.post.pk])).status_code, 404)

    def test_blocked_users_are_hidden_from_discovery(self):
        self.client.post(reverse("toggle_block", args=[self.bob.username]))
        response = self.client.get(reverse("pet-discover"), HTTP_ACCEPT="application/json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_unblock_restores_profile_visibility(self):
        self.client.post(reverse("toggle_block", args=[self.bob.username]))
        self.client.post(reverse("toggle_block", args=[self.bob.username]))
        self.assertFalse(UserBlock.objects.filter(blocker=self.alice, blocked=self.bob).exists())
        self.assertEqual(self.client.get(reverse("user_profile", args=[self.bob.username])).status_code, 200)

    def test_user_cannot_block_themselves(self):
        self.client.post(reverse("toggle_block", args=[self.alice.username]))
        self.assertFalse(UserBlock.objects.filter(blocker=self.alice).exists())

    def test_block_action_requires_post(self):
        response = self.client.get(reverse("toggle_block", args=[self.bob.username]))
        self.assertEqual(response.status_code, 405)
        self.assertFalse(UserBlock.objects.exists())

    def test_block_is_mutual_for_profile_visibility(self):
        UserBlock.objects.create(blocker=self.bob, blocked=self.alice)
        self.assertEqual(self.client.get(reverse("user_profile", args=[self.bob.username])).status_code, 404)
