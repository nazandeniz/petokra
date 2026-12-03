from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.db.models import Q

from pets.models import Comment, Follow, Notification, Pet, Post, UserBlock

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


    def test_mutual_blocks_unblock_only_my_own_block_and_never_redirect_to_hidden_profile(self):
        UserBlock.objects.create(blocker=self.alice, blocked=self.bob)
        UserBlock.objects.create(blocker=self.bob, blocked=self.alice)

        response = self.client.post(reverse("toggle_block", args=[self.bob.username]))

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("user_profile", args=[self.alice.username]))
        own_profile = self.client.get(reverse("user_profile", args=[self.alice.username]))
        self.assertEqual(own_profile.status_code, 200)
        self.assertNotContains(own_profile, "Blocked accounts")
        self.assertFalse(UserBlock.objects.filter(blocker=self.alice, blocked=self.bob).exists())
        self.assertTrue(UserBlock.objects.filter(blocker=self.bob, blocked=self.alice).exists())
        self.assertEqual(self.client.get(reverse("user_profile", args=[self.bob.username])).status_code, 404)

        bob_client = self.client_class()
        bob_client.force_login(self.bob)
        bob_client.post(reverse("toggle_block", args=[self.alice.username]))
        self.assertEqual(self.client.get(reverse("user_profile", args=[self.bob.username])).status_code, 200)

    def test_blocked_accounts_list_contains_only_accounts_i_blocked(self):
        UserBlock.objects.create(blocker=self.bob, blocked=self.alice)
        response = self.client.get(reverse("user_profile", args=[self.alice.username]))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Blocked accounts")
        self.assertNotContains(response, "@bob")

    def test_unblocking_removes_account_from_own_profile_list(self):
        UserBlock.objects.create(blocker=self.alice, blocked=self.bob)
        response = self.client.get(reverse("user_profile", args=[self.alice.username]))
        self.assertContains(response, "Engellenen hesaplar")
        self.assertContains(response, "@bob")

        response = self.client.post(reverse("toggle_block", args=[self.bob.username]))
        self.assertEqual(response.url, reverse("user_profile", args=[self.alice.username]))
        response = self.client.get(reverse("user_profile", args=[self.alice.username]))
        self.assertNotContains(response, "blocked-accounts-panel")
        self.assertEqual(list(response.context["blocked_users"]), [])


    def test_block_management_is_translated_in_turkish(self):
        UserBlock.objects.create(blocker=self.alice, blocked=self.bob)
        response = self.client.get(
            reverse("user_profile", args=[self.alice.username]),
            HTTP_ACCEPT_LANGUAGE="tr",
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Engellenen hesaplar")
        self.assertContains(response, "Engeli kaldır")


    def test_blocked_actor_is_hidden_from_notification_list_and_unread_badge(self):
        Notification.objects.create(
            recipient=self.alice,
            actor=self.bob,
            notification_type=Notification.TYPE_FOLLOW,
        )
        before = self.client.get(reverse("notification_unread_count"))
        self.assertEqual(before.json()["unread_count"], 1)

        UserBlock.objects.create(blocker=self.alice, blocked=self.bob)
        after = self.client.get(reverse("notification_unread_count"))
        inbox = self.client.get(reverse("notifications"))

        self.assertEqual(after.json()["unread_count"], 0)
        self.assertNotContains(inbox, "@bob")

    def test_blocked_users_cannot_open_each_others_follow_lists(self):
        UserBlock.objects.create(blocker=self.alice, blocked=self.bob)

        followers = self.client.get(
            reverse("user_followers", args=[self.bob.username])
        )
        following = self.client.get(
            reverse("user_following", args=[self.bob.username])
        )

        self.assertEqual(followers.status_code, 404)
        self.assertEqual(following.status_code, 404)

    def test_blocked_follow_action_returns_to_own_profile_without_404(self):
        UserBlock.objects.create(blocker=self.alice, blocked=self.bob)

        response = self.client.post(
            reverse("toggle_follow", args=[self.bob.username])
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.url,
            reverse("user_profile", args=[self.alice.username]),
        )
        self.assertFalse(
            Follow.objects.filter(
                Q(follower__in=[self.alice, self.bob]),
                following__in=[self.alice, self.bob],
            ).exists()
        )


    def test_blocked_users_cannot_edit_or_delete_old_comments(self):
        alice_post = Post.objects.create(
            author=self.alice,
            caption="A post by Alice",
        )
        comment = Comment.objects.create(
            post=alice_post,
            author=self.bob,
            text="An old comment",
        )
        UserBlock.objects.create(blocker=self.alice, blocked=self.bob)

        bob_client = self.client_class()
        bob_client.force_login(self.bob)

        edit_response = bob_client.get(
            reverse("edit_comment", args=[comment.pk])
        )
        delete_response = bob_client.post(
            reverse("delete_comment", args=[comment.pk])
        )

        self.assertEqual(edit_response.status_code, 404)
        self.assertEqual(delete_response.status_code, 404)
        self.assertTrue(Comment.objects.filter(pk=comment.pk).exists())
