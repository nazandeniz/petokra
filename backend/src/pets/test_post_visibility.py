from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from .models import Comment, Follow, Like, Post


User = get_user_model()


class PostVisibilityTests(TestCase):
    def setUp(self):
        self.author = User.objects.create_user(
            username="postowner",
            password="Safe-test-password-123",
        )
        self.viewer = User.objects.create_user(
            username="newmember",
            password="Safe-test-password-123",
        )
        self.public_post = Post.objects.create(
            author=self.author,
            caption="PUBLIC COMMUNITY MOMENT",
        )
        self.friends_post = Post.objects.create(
            author=self.author,
            caption="MUTUAL FRIENDS MOMENT",
            visibility=Post.VISIBILITY_FRIENDS,
        )
        self.private_post = Post.objects.create(
            author=self.author,
            caption="OWNER ONLY MOMENT",
            visibility=Post.VISIBILITY_PRIVATE,
        )

    def test_existing_and_new_posts_default_to_public(self):
        post = Post.objects.create(author=self.author, caption="Default visibility")
        self.assertEqual(post.visibility, Post.VISIBILITY_PUBLIC)

    def test_new_member_sees_public_feed_without_following_anyone(self):
        self.client.force_login(self.viewer)

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.public_post.caption)
        self.assertNotContains(response, self.friends_post.caption)
        self.assertNotContains(response, self.private_post.caption)

    def test_public_post_can_be_viewed_without_authentication(self):
        response = self.client.get(
            reverse("post_detail", args=[self.public_post.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.public_post.caption)

    def test_friends_post_requires_mutual_follow(self):
        self.client.force_login(self.viewer)

        Follow.objects.create(follower=self.viewer, following=self.author)
        response = self.client.get(
            reverse("post_detail", args=[self.friends_post.pk])
        )
        self.assertEqual(response.status_code, 404)

        Follow.objects.create(follower=self.author, following=self.viewer)
        response = self.client.get(
            reverse("post_detail", args=[self.friends_post.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.friends_post.caption)

    def test_private_post_is_visible_only_to_its_author(self):
        self.client.force_login(self.viewer)
        response = self.client.get(
            reverse("post_detail", args=[self.private_post.pk])
        )
        self.assertEqual(response.status_code, 404)

        self.client.force_login(self.author)
        response = self.client.get(
            reverse("post_detail", args=[self.private_post.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.private_post.caption)

    def test_profile_lists_only_posts_visible_to_the_visitor(self):
        self.client.force_login(self.viewer)
        url = reverse("user_profile", args=[self.author.username])

        response = self.client.get(url)
        self.assertContains(response, self.public_post.caption)
        self.assertNotContains(response, self.friends_post.caption)
        self.assertNotContains(response, self.private_post.caption)

        Follow.objects.create(follower=self.viewer, following=self.author)
        Follow.objects.create(follower=self.author, following=self.viewer)
        response = self.client.get(url)
        self.assertContains(response, self.friends_post.caption)
        self.assertNotContains(response, self.private_post.caption)

    def test_reels_apply_the_same_visibility_rules(self):
        public_reel = Post.objects.create(
            author=self.author,
            caption="PUBLIC REEL MOMENT",
            video="videos/test/public.mp4",
        )
        Post.objects.create(
            author=self.author,
            caption="PRIVATE REEL MOMENT",
            video="videos/test/private.mp4",
            visibility=Post.VISIBILITY_PRIVATE,
        )

        self.client.force_login(self.viewer)
        response = self.client.get(reverse("reels"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, public_reel.caption)
        self.assertNotContains(response, "PRIVATE REEL MOMENT")

    def test_posts_api_returns_only_visible_posts(self):
        api_client = APIClient()
        api_client.force_authenticate(user=self.viewer)

        response = api_client.get(reverse("post-list-create"))

        self.assertEqual(response.status_code, 200)
        post_ids = {item["id"] for item in response.json()}
        self.assertIn(self.public_post.pk, post_ids)
        self.assertNotIn(self.friends_post.pk, post_ids)
        self.assertNotIn(self.private_post.pk, post_ids)

    def test_invisible_post_cannot_be_liked_or_commented_on(self):
        self.client.force_login(self.viewer)

        like_response = self.client.post(
            reverse("toggle_like", args=[self.private_post.pk])
        )
        comment_response = self.client.post(
            reverse("add_comment", args=[self.private_post.pk]),
            {"text": "This should not be saved."},
        )

        self.assertEqual(like_response.status_code, 404)
        self.assertEqual(comment_response.status_code, 404)
        self.assertFalse(Like.objects.filter(post=self.private_post).exists())
        self.assertFalse(Comment.objects.filter(post=self.private_post).exists())

    def test_private_post_media_urls_do_not_bypass_visibility(self):
        self.private_post.image = "posts/2026/12/owner-only.jpg"
        self.private_post.save(update_fields=["image"])
        self.client.force_login(self.viewer)

        protected_url = reverse(
            "post_media",
            args=[self.private_post.pk, "image"],
        )
        legacy_url = "/media/" + self.private_post.image.name

        self.assertEqual(self.client.get(protected_url).status_code, 404)
        self.assertEqual(self.client.get(legacy_url).status_code, 404)
