from io import BytesIO

from django.contrib.auth import get_user_model
from django.test import RequestFactory
from django.contrib.admin.sites import AdminSite
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from PIL import Image
from rest_framework.test import APIClient

from config.views import PetForm, PostForm
from .models import Comment, Follow, Notification, Pet, Post, Report, UserBlock
from .admin import ReportAdmin


User = get_user_model()


class PetManagementTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="petowner",
            password="Safe-test-password-123",
        )
        self.other_user = User.objects.create_user(
            username="anotheruser",
            password="Safe-test-password-123",
        )
        self.private_pet = Pet.objects.create(
            owner=self.owner,
            name="Misket",
            species="cat",
            notes="Private medical note",
            city="Istanbul",
            is_public=False,
        )

    def pet_form_data(self, **overrides):
        data = {
            "name": "Misket",
            "species": "cat",
            "breed": "Domestic shorthair",
            "birth_date": "",
            "photo_url": "",
            "bio": "Curious and friendly",
            "city": "Istanbul",
            "notes": "Private medical note",
        }
        data.update(overrides)
        return data

    def test_owner_can_edit_pet_and_enable_public_visibility(self):
        self.client.force_login(self.owner)

        response = self.client.post(
            reverse("edit_pet", args=[self.private_pet.pk]),
            self.pet_form_data(is_public="on", name="Misket Updated"),
        )

        self.assertRedirects(response, reverse("dashboard"))
        self.private_pet.refresh_from_db()
        self.assertEqual(self.private_pet.name, "Misket Updated")
        self.assertTrue(self.private_pet.is_public)

    def test_another_user_cannot_edit_pet(self):
        self.client.force_login(self.other_user)

        response = self.client.get(
            reverse("edit_pet", args=[self.private_pet.pk])
        )

        self.assertEqual(response.status_code, 404)

    def test_another_user_cannot_delete_pet(self):
        self.client.force_login(self.other_user)

        response = self.client.post(
            reverse("delete_pet", args=[self.private_pet.pk])
        )

        self.assertEqual(response.status_code, 404)
        self.assertTrue(Pet.objects.filter(pk=self.private_pet.pk).exists())

    def test_pet_delete_requires_post(self):
        self.client.force_login(self.owner)

        response = self.client.get(
            reverse("delete_pet", args=[self.private_pet.pk])
        )

        self.assertEqual(response.status_code, 405)
        self.assertTrue(Pet.objects.filter(pk=self.private_pet.pk).exists())

    def test_owner_can_delete_pet(self):
        self.client.force_login(self.owner)

        response = self.client.post(
            reverse("delete_pet", args=[self.private_pet.pk])
        )

        self.assertRedirects(response, reverse("dashboard"))
        self.assertFalse(Pet.objects.filter(pk=self.private_pet.pk).exists())

    def test_discovery_returns_only_public_safe_fields(self):
        public_pet = Pet.objects.create(
            owner=self.owner,
            name="Tarçın",
            species="cat",
            breed="Tabby",
            city="Istanbul",
            bio="Loves sunny windows",
            notes="Do not expose this note",
            is_public=True,
        )
        Pet.objects.create(
            owner=self.owner,
            name="Hidden pet",
            species="dog",
            is_public=False,
        )

        response = self.client.get(
            reverse("pet-discover"),
            HTTP_ACCEPT="application/json",
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual([item["id"] for item in payload], [public_pet.pk])
        self.assertNotIn("notes", payload[0])
        self.assertNotIn("birth_date", payload[0])
        self.assertEqual(payload[0]["owner_username"], self.owner.username)
        self.assertEqual(
            payload[0]["owner_profile_url"],
            reverse("user_profile", args=[self.owner.username]),
        )
        self.assertEqual(
            payload[0]["pet_detail_url"],
            reverse("pet_detail", args=[public_pet.pk]),
        )

    def test_discovery_filters_species_city_and_name(self):
        target = Pet.objects.create(
            owner=self.owner,
            name="Tarçın",
            species="cat",
            city="Istanbul",
            is_public=True,
        )
        Pet.objects.create(
            owner=self.owner,
            name="Buddy",
            species="dog",
            city="Istanbul",
            is_public=True,
        )

        response = self.client.get(
            reverse("pet-discover"),
            {"species": "cat", "city": "istan", "search": "tar"},
            HTTP_ACCEPT="application/json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["id"] for item in response.json()], [target.pk])

    def test_public_profile_hides_private_pets_from_other_users(self):
        self.client.force_login(self.other_user)

        response = self.client.get(
            reverse("user_profile", args=[self.owner.username])
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, self.private_pet.name)

    def test_owner_can_see_own_private_pet_on_profile(self):
        self.client.force_login(self.owner)

        response = self.client.get(
            reverse("user_profile", args=[self.owner.username])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.private_pet.name)

    def test_pet_api_is_scoped_to_authenticated_owner(self):
        api_client = APIClient()
        api_client.force_authenticate(user=self.other_user)

        response = api_client.get(
            reverse("pet-list-create"),
            HTTP_ACCEPT="application/json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

        detail_response = api_client.get(
            reverse("pet-detail", args=[self.private_pet.pk]),
            HTTP_ACCEPT="application/json",
        )
        self.assertEqual(detail_response.status_code, 404)


class DashboardPresentationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="dashboarduser",
            password="Safe-test-password-123",
        )
        self.client.force_login(self.user)

    def test_dashboard_shows_pet_first_layout_and_collapsed_compose_panels(self):
        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "dashboard-pets-section")
        self.assertContains(response, 'data-open-target="#add-pet"')
        self.assertContains(response, 'data-open-target="#create-post"')
        self.assertContains(response, 'id="add-pet"')
        self.assertContains(response, 'id="create-post"')
        self.assertNotContains(response, 'id="add-pet" open')
        self.assertNotContains(response, 'id="create-post" open')


    def test_dashboard_navigation_has_one_global_link_per_destination(self):
        response = self.client.get(reverse("dashboard"))
        html = response.content.decode()

        self.assertEqual(html.count('href="/kesfet/"'), 1)
        self.assertEqual(html.count('href="/reels/"'), 1)
        self.assertEqual(
            html.count('href="/kullanici/dashboarduser/"'),
            1,
        )
        self.assertIn('href="/panelim/" aria-current="page"', html)
        self.assertNotIn("Reels'i keşfet", html)

        actions_start = html.index('class="dashboard-actions"')
        actions_end = html.index("</div>", actions_start)
        actions = html[actions_start:actions_end]

        self.assertEqual(actions.count("data-open-target="), 2)
        self.assertNotIn("href=", actions)

    def test_invalid_pet_form_stays_open_so_errors_are_visible(self):
        response = self.client.post(
            reverse("dashboard"),
            {"add_pet": "1", "name": ""},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="add-pet" open')

    def test_public_homepage_explains_core_product_features(self):
        self.client.logout()
        response = self.client.get(reverse("home"), HTTP_ACCEPT_LANGUAGE="en")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "A social home for pets")
        self.assertContains(response, "Every pet has a story")
        self.assertContains(response, "Share the little moments")
        self.assertContains(response, "Find their next best friend")

    def test_authenticated_navigation_renders_namespaced_chat_link(self):
        user = User.objects.create_user(username="navchat", password="Safe-test-password-123")
        self.client.force_login(user)

        response = self.client.get(reverse("settings"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'href="/mesajlar/"')
        self.assertContains(response, "Messages")



def make_test_image(name="petokra-test.png", size=(16, 16)):
    buffer = BytesIO()
    Image.new("RGB", size, color=(80, 140, 100)).save(buffer, format="PNG")
    return SimpleUploadedFile(
        name,
        buffer.getvalue(),
        content_type="image/png",
    )


class PetPhotosAndPostAssociationTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="photoowner",
            password="Safe-test-password-123",
        )
        self.other_user = User.objects.create_user(
            username="photoother",
            password="Safe-test-password-123",
        )
        self.own_pet = Pet.objects.create(
            owner=self.owner,
            name="Tarçın",
            species="cat",
            is_public=True,
        )
        self.other_pet = Pet.objects.create(
            owner=self.other_user,
            name="Buddy",
            species="dog",
            is_public=True,
        )

    def test_pet_form_accepts_a_valid_uploaded_photo(self):
        form = PetForm(
            data={
                "name": "Misket",
                "species": "cat",
                "breed": "",
                "birth_date": "",
                "photo_url": "",
                "bio": "A friendly cat",
                "city": "Istanbul",
                "is_public": "on",
                "notes": "",
            },
            files={"photo": make_test_image()},
        )

        self.assertTrue(form.is_valid(), form.errors)
        pet = form.save(commit=False)
        pet.owner = self.owner
        pet.save()

        self.assertTrue(pet.photo)
        self.assertTrue(pet.photo.name.startswith("pets/"))

    def test_post_form_lists_only_the_current_owners_pets(self):
        form = PostForm(user=self.owner)
        pet_ids = set(form.fields["pet"].queryset.values_list("id", flat=True))

        self.assertEqual(pet_ids, {self.own_pet.pk})
        self.assertNotIn(self.other_pet.pk, pet_ids)

    def test_post_form_rejects_another_users_pet(self):
        form = PostForm(
            data={
                "pet": str(self.other_pet.pk),
                "caption": "A post that should not attach to another owner's pet",
            },
            files={"media_file": make_test_image("post.png")},
            user=self.owner,
        )

        self.assertFalse(form.is_valid())
        self.assertIn("pet", form.errors)

    def test_post_form_can_save_a_post_linked_to_owners_pet(self):
        form = PostForm(
            data={
                "pet": str(self.own_pet.pk),
                "caption": "Tarçın in the sunshine",
            },
            files={"media_file": make_test_image("tarcin.png")},
            user=self.owner,
        )

        self.assertTrue(form.is_valid(), form.errors)
        post = form.save(commit=False)
        post.author = self.owner
        post.save()

        self.assertEqual(post.pet, self.own_pet)
        self.assertEqual(post.author, self.owner)

    def test_api_rejects_pet_photos_over_25_megapixels(self):
        api_client = APIClient()
        api_client.force_authenticate(user=self.owner)

        response = api_client.post(
            reverse("pet-list-create"),
            {
                "name": "Oversized image pet",
                "species": "cat",
                "photo": make_test_image("oversized-pet.png", size=(5001, 5001)),
                "is_public": "true",
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("photo", response.data)

    def test_api_rejects_associating_a_post_with_another_users_pet(self):
        api_client = APIClient()
        api_client.force_authenticate(user=self.owner)

        response = api_client.post(
            reverse("post-list-create"),
            {
                "pet": str(self.other_pet.pk),
                "caption": "Invalid pet association",
                "image": make_test_image("api-post.png"),
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("pet", response.data)

    def test_api_accepts_an_uploaded_pet_profile_photo(self):
        api_client = APIClient()
        api_client.force_authenticate(user=self.owner)

        response = api_client.post(
            reverse("pet-list-create"),
            {
                "name": "New cat",
                "species": "cat",
                "photo": make_test_image("new-cat.png"),
                "is_public": "true",
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, 201, response.data)
        created_pet = Pet.objects.get(name="New cat", owner=self.owner)
        self.assertTrue(created_pet.photo)


    def test_discovery_api_returns_uploaded_pet_photo_without_private_fields(self):
        self.own_pet.notes = "Private note"
        self.own_pet.save(update_fields=["notes"])
        self.own_pet.photo.save("tarcin.png", make_test_image(), save=True)

        response = self.client.get(
            reverse("pet-discover"),
            HTTP_ACCEPT="application/json",
        )

        self.assertEqual(response.status_code, 200)
        item = next(row for row in response.json() if row["id"] == self.own_pet.pk)
        self.assertTrue(item["photo"].endswith(self.own_pet.photo.name))
        self.assertNotIn("notes", item)
        self.assertNotIn("birth_date", item)

    def test_api_can_create_a_post_for_the_authenticated_users_pet(self):
        api_client = APIClient()
        api_client.force_authenticate(user=self.owner)

        response = api_client.post(
            reverse("post-list-create"),
            {
                "pet": str(self.own_pet.pk),
                "caption": "Tarçın enjoying the sunshine",
                "image": make_test_image("api-tarcin.png"),
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, 201, response.data)
        post = Post.objects.get(author=self.owner)
        self.assertEqual(post.pet, self.own_pet)
 


    def test_post_api_accepts_video_upload_and_returns_playback_url(self):
        api_client = APIClient()
        api_client.force_authenticate(user=self.owner)

        response = api_client.post(
            reverse("post-list-create"),
            {
                "caption": "A little video from Tarçın",
                "video": SimpleUploadedFile(
                    "tarcin.mp4",
                    b"test-video-content",
                    content_type="video/mp4",
                ),
                "pet": str(self.own_pet.pk),
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, 201, response.data)
        post = Post.objects.get(author=self.owner, caption="A little video from Tarçın")
        self.assertTrue(post.video.name.endswith("tarcin.mp4"))
        self.assertIn(reverse("post_media", args=[post.pk, "video"]), response.data["video_url"])
        self.assertIsNone(response.data["image_url"])

    def test_post_api_rejects_unsupported_video_extension(self):
        api_client = APIClient()
        api_client.force_authenticate(user=self.owner)

        response = api_client.post(
            reverse("post-list-create"),
            {
                "caption": "An unsupported video",
                "video": SimpleUploadedFile(
                    "clip.mov",
                    b"not-an-allowed-format",
                    content_type="video/quicktime",
                ),
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("video", response.data)

    def test_deleting_a_pet_keeps_its_posts_and_clears_the_association(self):
        post = Post.objects.create(
            author=self.owner,
            pet=self.own_pet,
            caption="A memory with Tarçın",
        )

        self.own_pet.delete()
        post.refresh_from_db()

        self.assertIsNone(post.pet)


class FeedCommentAndPhotoPresentationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="pawsowner",
            password="Safe-test-password-123",
        )
        self.pet = Pet.objects.create(
            owner=self.user,
            name="Misket",
            species="cat",
            is_public=True,
        )
        self.pet.photo.save("misket.png", make_test_image("misket.png"), save=True)
        self.post = Post.objects.create(
            author=self.user,
            pet=self.pet,
            caption="Misket's afternoon",
            image=make_test_image("post.png"),
        )
        for index in range(5):
            Comment.objects.create(
                post=self.post,
                author=self.user,
                text=f"Comment number {index + 1}",
            )
        self.client.force_login(self.user)

    def test_dashboard_shows_first_three_comments_and_expand_control(self):
        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertIn('id="comments-%s"' % self.post.pk, html)
        self.assertIn("Show all comments (3)", html)
        self.assertEqual(
            html.count('class="comment-item" hidden'),
            3,
        )

    def test_pet_photo_is_keyboard_accessible_and_opens_lightbox(self):
        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-lightbox="true"')
        self.assertContains(response, 'aria-label="Enlarge pet photo"')
        self.assertContains(response, 'id="petPhotoLightbox"')
        self.assertContains(response, 'class="post-media-frame"')
        self.assertContains(response, 'class="post-photo"')
        self.assertContains(response, 'class="post-pet-slot"')
        self.assertContains(response, 'class="post-caption-slot"')
        self.assertContains(response, 'class="post-comments-summary"')
        self.assertContains(response, '<details class="post-comments">')
        self.assertContains(response, '<details class="comment-composer">')


class TurkishHomepageTranslationTests(TestCase):
    def test_turkish_language_translates_homepage_and_navigation(self):
        response = self.client.get("/", HTTP_ACCEPT_LANGUAGE="tr")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.wsgi_request.LANGUAGE_CODE, "tr")
        self.assertContains(response, "Ana sayfa")
        self.assertContains(response, "Keşfet")
        self.assertContains(response, "PATİLİ DOSTLARIMIZ İÇİN")
        self.assertContains(response, "Onların dünyası")
        self.assertContains(response, "Küçük anları paylaş")
        self.assertContains(response, "Yeni dostlar edin")
        self.assertNotContains(response, "Their world")
        self.assertNotContains(response, "Share the little moments")


class InAppNotificationTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="postowner",
            password="Safe-test-password-123",
        )
        self.actor = User.objects.create_user(
            username="petfriend",
            password="Safe-test-password-123",
        )
        self.post = Post.objects.create(
            author=self.owner,
            caption="Misket in the garden",
        )

    def test_like_creates_notification_for_post_owner_only(self):
        self.client.force_login(self.actor)

        response = self.client.post(reverse("toggle_like", args=[self.post.pk]))

        self.assertEqual(response.status_code, 302)
        notification = Notification.objects.get(recipient=self.owner)
        self.assertEqual(notification.actor, self.actor)
        self.assertEqual(notification.notification_type, Notification.TYPE_LIKE)
        self.assertEqual(notification.post, self.post)

    def test_comment_creates_notification_and_keeps_comment_reference(self):
        self.client.force_login(self.actor)

        response = self.client.post(
            reverse("add_comment", args=[self.post.pk]),
            {"text": "What a lovely pet!"},
        )

        self.assertEqual(response.status_code, 302)
        notification = Notification.objects.get(recipient=self.owner)
        self.assertEqual(notification.notification_type, Notification.TYPE_COMMENT)
        self.assertEqual(notification.comment.text, "What a lovely pet!")
        self.assertEqual(
            response.url,
            f"{reverse('post_detail', args=[self.post.pk])}#comment-{notification.comment_id}",
        )

    def test_follow_creates_notification_for_followed_user(self):
        self.client.force_login(self.actor)

        response = self.client.post(
            reverse("toggle_follow", args=[self.owner.username])
        )

        self.assertEqual(response.status_code, 302)
        notification = Notification.objects.get(recipient=self.owner)
        self.assertEqual(notification.actor, self.actor)
        self.assertEqual(notification.notification_type, Notification.TYPE_FOLLOW)
        self.assertIsNone(notification.post)

    def test_own_like_does_not_create_self_notification(self):
        self.client.force_login(self.owner)

        self.client.post(reverse("toggle_like", args=[self.post.pk]))

        self.assertFalse(Notification.objects.exists())

    def test_notifications_are_private_and_unread_count_is_in_header(self):
        Notification.objects.create(
            recipient=self.owner,
            actor=self.actor,
            notification_type=Notification.TYPE_LIKE,
            post=self.post,
        )

        self.client.force_login(self.owner)
        response = self.client.get(reverse("notifications"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "@petfriend")
        self.assertContains(response, "notification-nav-badge")

        self.client.force_login(self.actor)
        response = self.client.get(reverse("notifications"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "@petfriend")

    def test_unread_count_endpoint_returns_only_current_users_count(self):
        Notification.objects.create(
            recipient=self.owner,
            actor=self.actor,
            notification_type=Notification.TYPE_FOLLOW,
        )
        Notification.objects.create(
            recipient=self.actor,
            actor=self.owner,
            notification_type=Notification.TYPE_FOLLOW,
        )
        self.client.force_login(self.owner)

        response = self.client.get(reverse("notification_unread_count"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"unread_count": 1})

    def test_opening_comment_notification_targets_the_exact_comment(self):
        comment = Comment.objects.create(
            post=self.post,
            author=self.actor,
            text="A comment to jump to",
        )
        notification = Notification.objects.create(
            recipient=self.owner,
            actor=self.actor,
            notification_type=Notification.TYPE_COMMENT,
            post=self.post,
            comment=comment,
        )
        self.client.force_login(self.owner)

        response = self.client.get(
            reverse("open_notification", args=[notification.pk])
        )

        self.assertRedirects(
            response,
            f"{reverse('post_detail', args=[self.post.pk])}#comment-{comment.pk}",
            fetch_redirect_response=False,
        )
        notification.refresh_from_db()
        self.assertIsNotNone(notification.read_at)

    def test_post_detail_shows_the_post_and_its_comment_thread(self):
        comment = Comment.objects.create(
            post=self.post,
            author=self.actor,
            text="A reply in the post detail",
        )

        response = self.client.get(reverse("post_detail", args=[self.post.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Misket in the garden")
        self.assertContains(response, "A reply in the post detail")
        self.assertContains(response, f'id="comment-{comment.pk}"')
        self.assertContains(response, "post-detail-card")

    def test_notification_inbox_uses_turkish_translations(self):
        Notification.objects.create(
            recipient=self.owner,
            actor=self.actor,
            notification_type=Notification.TYPE_FOLLOW,
        )
        self.client.force_login(self.owner)

        response = self.client.get(
            reverse("notifications"),
            HTTP_ACCEPT_LANGUAGE="tr",
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Bildirimler")
        self.assertContains(response, "seni takip etmeye başladı")

    def test_mark_all_as_read_only_updates_current_users_notifications(self):
        own_notification = Notification.objects.create(
            recipient=self.owner,
            actor=self.actor,
            notification_type=Notification.TYPE_LIKE,
            post=self.post,
        )
        other_notification = Notification.objects.create(
            recipient=self.actor,
            actor=self.owner,
            notification_type=Notification.TYPE_LIKE,
            post=self.post,
        )
        self.client.force_login(self.owner)

        response = self.client.post(reverse("mark_all_notifications_read"))

        self.assertRedirects(response, reverse("notifications"), fetch_redirect_response=False)
        own_notification.refresh_from_db()
        other_notification.refresh_from_db()
        self.assertIsNotNone(own_notification.read_at)
        self.assertIsNone(other_notification.read_at)


class LanguageConsistencyTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="languageuser",
            password="Safe-test-password-123",
        )
        self.pet = Pet.objects.create(
            owner=self.user,
            name="Misket",
            species="cat",
            is_public=True,
        )
        self.post = Post.objects.create(
            author=self.user,
            pet=self.pet,
            caption="A post used to verify language persistence.",
        )
        self.comment = Comment.objects.create(
            post=self.post,
            author=self.user,
            text="A comment used to verify language persistence.",
        )
        self.client.force_login(self.user)

    def _switch_language(self, language):
        response = self.client.post(
            reverse("set_language"),
            {
                "language": language,
                "next": reverse("dashboard"),
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("dashboard"))
        self.assertIn("django_language", response.cookies)

    def _assert_pages_use_language(self, language, pages):
        for url, expected_text in pages:
            with self.subTest(language=language, url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.wsgi_request.LANGUAGE_CODE, language)
                self.assertContains(response, expected_text)
                self.assertContains(response, f'<html lang="{language}">')

    def test_english_selection_persists_across_every_main_screen(self):
        self._switch_language("en")

        pages = [
            (reverse("home"), "YOUR PETOKRA COMMUNITY"),
            (reverse("dashboard"), "PetOkra feed"),
            (reverse("discover"), "Meet your new"),
            (reverse("user_profile", args=[self.user.username]), "Followers"),
            (reverse("user_followers", args=[self.user.username]), "Followers"),
            (reverse("user_following", args=[self.user.username]), "Following"),
            (reverse("post_detail", args=[self.post.pk]), "Comments"),
            (reverse("reels"), "No Reels yet"),
            (reverse("notifications"), "You are all caught up"),
            (reverse("edit_pet", args=[self.pet.pk]), "Edit pet profile"),
            (reverse("edit_post", args=[self.post.pk]), "Edit post"),
            (reverse("edit_profile"), "Edit profile"),
            (reverse("edit_comment", args=[self.comment.pk]), "Edit comment"),
        ]
        self._assert_pages_use_language("en", pages)

        dashboard = self.client.get(reverse("dashboard"))
        self.assertNotContains(dashboard, "Patili dostlarının dünyasına")
        self.assertNotContains(dashboard, "PetOkra Akışı")

    def test_turkish_selection_persists_across_every_main_screen(self):
        self._switch_language("tr")

        pages = [
            (reverse("home"), "PETOKRA TOPLULUĞUN"),
            (reverse("dashboard"), "PetOkra Akışı"),
            (reverse("discover"), "Keşfet"),
            (reverse("user_profile", args=[self.user.username]), "Takipçiler"),
            (reverse("user_followers", args=[self.user.username]), "Takipçiler"),
            (reverse("user_following", args=[self.user.username]), "Takip edilenler"),
            (reverse("post_detail", args=[self.post.pk]), "Yorumlar"),
            (reverse("reels"), "Henüz Reels yok"),
            (reverse("notifications"), "Bildirimler"),
            (reverse("edit_pet", args=[self.pet.pk]), "Hayvan profilini düzenle"),
            (reverse("edit_post", args=[self.post.pk]), "Gönderiyi düzenle"),
            (reverse("edit_profile"), "Profili düzenle"),
            (reverse("edit_comment", args=[self.comment.pk]), "Yorumu düzenle"),
        ]
        self._assert_pages_use_language("tr", pages)


class ReportWorkflowTests(TestCase):
    def setUp(self):
        self.reporter = User.objects.create_user(
            username="reporter",
            password="Safe-test-password-123",
        )
        self.target = User.objects.create_user(
            username="reporteduser",
            password="Safe-test-password-123",
        )
        self.moderator = User.objects.create_user(
            username="moderator",
            password="Safe-test-password-123",
            is_staff=True,
            is_superuser=True,
        )
        self.post = Post.objects.create(
            author=self.target,
            caption="A post that can be reported.",
        )
        self.client.force_login(self.reporter)

    def test_report_user_form_is_available_only_to_authenticated_users(self):
        response = self.client.get(
            reverse("report_user", args=[self.target.username])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Report content")
        self.assertContains(response, "Your report is confidential")
        self.assertContains(response, "Fake or impersonation account")
        self.assertNotContains(response, 'name="reporter"')
        self.assertNotContains(response, "Reporter:")

        self.client.logout()
        response = self.client.get(
            reverse("report_user", args=[self.target.username])
        )
        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('report_user', args=[self.target.username])}",
            fetch_redirect_response=False,
        )

    def test_user_report_is_saved_without_exposing_reporter_to_target(self):
        response = self.client.post(
            reverse("report_user", args=[self.target.username]),
            {
                "reason": Report.REASON_FAKE_ACCOUNT,
                "description": "This profile appears to impersonate someone.",
            },
        )

        self.assertRedirects(
            response,
            reverse("user_profile", args=[self.target.username]),
            fetch_redirect_response=False,
        )
        report = Report.objects.get()
        self.assertEqual(report.reporter, self.reporter)
        self.assertEqual(report.target_user, self.target)
        self.assertIsNone(report.target_post)
        self.assertEqual(report.reason, Report.REASON_FAKE_ACCOUNT)
        self.assertEqual(report.status, Report.STATUS_PENDING)

        # The target profile never displays who submitted the report.
        self.client.force_login(self.target)
        profile = self.client.get(
            reverse("user_profile", args=[self.target.username])
        )
        self.assertNotContains(profile, "reporter")
        self.assertNotContains(profile, "This profile appears to impersonate")

    def test_post_report_is_saved_and_redirects_to_post(self):
        response = self.client.post(
            reverse("report_post", args=[self.post.pk]),
            {
                "reason": Report.REASON_SPAM,
                "description": "Repeated promotional content.",
            },
        )

        self.assertRedirects(
            response,
            reverse("post_detail", args=[self.post.pk]),
            fetch_redirect_response=False,
        )
        report = Report.objects.get()
        self.assertEqual(report.reporter, self.reporter)
        self.assertEqual(report.target_post, self.post)
        self.assertIsNone(report.target_user)
        self.assertEqual(report.reason, Report.REASON_SPAM)

    def test_reporter_cannot_report_their_own_account_or_post(self):
        self.client.get(reverse("report_user", args=[self.reporter.username]))
        self.client.post(
            reverse("report_user", args=[self.reporter.username]),
            {"reason": Report.REASON_OTHER},
        )
        self.assertFalse(Report.objects.exists())

        own_post = Post.objects.create(
            author=self.reporter,
            caption="My own post.",
        )
        self.client.get(reverse("report_post", args=[own_post.pk]))
        self.client.post(
            reverse("report_post", args=[own_post.pk]),
            {"reason": Report.REASON_OTHER},
        )
        self.assertFalse(Report.objects.exists())

    def test_duplicate_active_user_and_post_reports_are_prevented(self):
        user_url = reverse("report_user", args=[self.target.username])
        user_data = {"reason": Report.REASON_HARASSMENT}
        self.client.post(user_url, user_data)
        self.client.post(user_url, user_data)
        self.assertEqual(Report.objects.filter(target_user=self.target).count(), 1)

        post_url = reverse("report_post", args=[self.post.pk])
        post_data = {"reason": Report.REASON_SPAM}
        self.client.post(post_url, post_data)
        self.client.post(post_url, post_data)
        self.assertEqual(Report.objects.filter(target_post=self.post).count(), 1)

    def test_report_can_be_submitted_again_after_previous_report_is_closed(self):
        url = reverse("report_user", args=[self.target.username])
        self.client.post(url, {"reason": Report.REASON_SPAM})
        first_report = Report.objects.get()
        first_report.status = Report.STATUS_DISMISSED
        first_report.save(update_fields=["status"])

        self.client.post(url, {"reason": Report.REASON_HARASSMENT})
        self.assertEqual(
            Report.objects.filter(reporter=self.reporter, target_user=self.target).count(),
            2,
        )

    def test_invalid_reason_does_not_create_a_report(self):
        response = self.client.post(
            reverse("report_post", args=[self.post.pk]),
            {"reason": "made_up_reason"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Report.objects.exists())
        self.assertContains(response, "Select a valid choice")

    def test_moderator_admin_action_records_resolution(self):
        report = Report.objects.create(
            reporter=self.reporter,
            target_post=self.post,
            reason=Report.REASON_INAPPROPRIATE,
        )
        request = RequestFactory().post("/admin/pets/report/")
        request.user = self.moderator
        report_admin = ReportAdmin(Report, AdminSite())

        report_admin.resolve_reports(
            request,
            Report.objects.filter(pk=report.pk),
        )

        report.refresh_from_db()
        self.assertEqual(report.status, Report.STATUS_RESOLVED)
        self.assertEqual(report.reviewed_by, self.moderator)
        self.assertIsNotNone(report.reviewed_at)

    def test_report_links_are_present_on_profile_feed_post_detail_and_reels(self):
        Follow.objects.create(
            follower=self.reporter,
            following=self.target,
        )
        profile = self.client.get(
            reverse("user_profile", args=[self.target.username])
        )
        post_detail = self.client.get(reverse("post_detail", args=[self.post.pk]))
        dashboard = self.client.get(reverse("dashboard"))

        self.assertContains(profile, reverse("report_user", args=[self.target.username]))
        self.assertContains(post_detail, reverse("report_post", args=[self.post.pk]))
        self.assertContains(dashboard, reverse("report_post", args=[self.post.pk]))

        self.post.video = "videos/report-test.mp4"
        self.post.save(update_fields=["video"])
        reels = self.client.get(reverse("reels"))
        self.assertEqual(reels.status_code, 200)
        self.assertContains(reels, reverse("report_post", args=[self.post.pk]))

    def test_report_form_uses_the_selected_turkish_language(self):
        response = self.client.get(
            reverse("report_post", args=[self.post.pk]),
            HTTP_ACCEPT_LANGUAGE="tr",
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "İçeriği şikâyet et")
        self.assertContains(response, "Spam veya yanıltıcı içerik")
        self.assertContains(response, "Şikâyetin gizlidir.")






class DiscoverPetNavigationTests(TestCase):
    def test_pet_name_in_discovery_card_is_rendered_as_a_profile_link(self):
        response = self.client.get(reverse("discover"))
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertIn('className = "discover-pet-title-link"', html)
        self.assertIn("titleLink.href = pet.pet_detail_url", html)
        self.assertIn('owner.href = ownerProfileUrl', html)

class ReelsProfileNavigationTests(TestCase):
    def setUp(self):
        self.creator = User.objects.create_user(
            username="reelcreator",
            password="Safe-test-password-123",
        )
        self.viewer = User.objects.create_user(
            username="reelviewer",
            password="Safe-test-password-123",
        )
        self.reel = Post.objects.create(
            author=self.creator,
            video=SimpleUploadedFile(
                "petokra-reel.mp4",
                b"test-video-content",
                content_type="video/mp4",
            ),
            caption="A happy moment",
        )
        self.client.force_login(self.viewer)

    def test_reel_author_username_links_to_the_author_profile(self):
        response = self.client.get(reverse("reels"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            f'href="{reverse("user_profile", args=[self.creator.username])}"',
        )
        self.assertContains(response, 'class="reel-user-link"')
        self.assertContains(response, f"@{self.creator.username}")

    def test_profile_avatar_uses_a_dedicated_fillable_image_element(self):
        self.creator.profile.avatar.save(
            "reelcreator.png",
            make_test_image("reelcreator.png"),
            save=True,
        )
        response = self.client.get(
            reverse("user_profile", args=[self.creator.username])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'class="profile-avatar-image"')



class PublicPetDetailPageTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="detailowner",
            password="Safe-test-password-123",
        )
        self.visitor = User.objects.create_user(
            username="detailvisitor",
            password="Safe-test-password-123",
        )
        self.public_pet = Pet.objects.create(
            owner=self.owner,
            name="Zeze",
            species="dog",
            breed="Cane Corso",
            city="Istanbul",
            bio="A gentle big friend",
            is_public=True,
        )
        self.private_pet = Pet.objects.create(
            owner=self.owner,
            name="PrivateMisket",
            species="cat",
            is_public=False,
        )

    def test_public_pet_detail_shows_pet_information_and_owner_link(self):
        response = self.client.get(reverse("pet_detail", args=[self.public_pet.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Zeze")
        self.assertContains(response, "Cane Corso")
        self.assertContains(
            response,
            reverse("user_profile", args=[self.owner.username]),
        )

    def test_private_pet_detail_is_hidden_from_anonymous_and_other_users(self):
        anonymous_response = self.client.get(
            reverse("pet_detail", args=[self.private_pet.pk])
        )
        self.assertEqual(anonymous_response.status_code, 404)

        self.client.force_login(self.visitor)
        visitor_response = self.client.get(
            reverse("pet_detail", args=[self.private_pet.pk])
        )
        self.assertEqual(visitor_response.status_code, 404)

    def test_owner_can_view_their_own_private_pet_detail(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("pet_detail", args=[self.private_pet.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "PrivateMisket")

    def test_blocked_relationship_hides_public_pet_detail(self):
        from pets.models import UserBlock

        self.client.force_login(self.visitor)
        UserBlock.objects.create(blocker=self.owner, blocked=self.visitor)

        response = self.client.get(reverse("pet_detail", args=[self.public_pet.pk]))
        self.assertEqual(response.status_code, 404)

    def test_profile_pet_name_and_card_open_pet_detail(self):
        profile = self.client.get(
            reverse("user_profile", args=[self.owner.username])
        )
        self.assertEqual(profile.status_code, 200)
        self.assertContains(
            profile,
            f'href="{reverse("pet_detail", args=[self.public_pet.pk])}"',
        )



class AccountSettingsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="settingsuser",
            email="settings@example.com",
            password="Safe-test-password-123",
        )
        self.other = User.objects.create_user(
            username="settingsother",
            password="Safe-test-password-123",
        )
        self.public_pet = Pet.objects.create(
            owner=self.user,
            name="Misket",
            species="cat",
            is_public=True,
        )
        self.private_pet = Pet.objects.create(
            owner=self.user,
            name="Tarçın",
            species="cat",
            is_public=False,
        )
        self.client.force_login(self.user)

    def test_settings_page_shows_account_profile_security_and_privacy_sections(self):
        response = self.client.get(reverse("settings"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "settings-account")
        self.assertContains(response, "settings-profile")
        self.assertContains(response, "settings-security")
        self.assertContains(response, "settings-privacy")
        self.assertContains(response, "settings-danger-zone")

    def test_email_can_be_updated_only_with_current_password(self):
        invalid = self.client.post(
            reverse("settings"),
            {
                "action": "update_email",
                "username": "renameduser",
                "email": "new@example.com",
                "current_password": "wrong-password",
            },
        )
        self.assertEqual(invalid.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "settings@example.com")

        valid = self.client.post(
            reverse("settings"),
            {
                "action": "update_email",
                "username": "renameduser",
                "email": "new@example.com",
                "current_password": "Safe-test-password-123",
            },
        )
        self.assertRedirects(valid, reverse("settings"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "new@example.com")
        self.assertEqual(self.user.username, "renameduser")
        self.assertEqual(
            self.client.get(reverse("user_profile", args=["renameduser"])).status_code,
            200,
        )

    def test_duplicate_username_cannot_be_saved_from_settings(self):
        response = self.client.post(
            reverse("settings"),
            {
                "action": "update_email",
                "username": self.other.username,
                "email": self.user.email,
                "current_password": "Safe-test-password-123",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, "settingsuser")

    def test_profile_bio_can_be_updated_from_settings(self):
        response = self.client.post(
            reverse("settings"),
            {"action": "update_profile", "bio": "I love my pets."},
        )
        self.assertRedirects(response, reverse("settings"))
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.bio, "I love my pets.")

    def test_password_can_be_changed_without_logging_out_current_session(self):
        response = self.client.post(
            reverse("settings"),
            {
                "action": "change_password",
                "old_password": "Safe-test-password-123",
                "new_password1": "Another-safe-password-456!",
                "new_password2": "Another-safe-password-456!",
            },
        )
        self.assertRedirects(response, reverse("settings"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Another-safe-password-456!"))
        self.assertEqual(self.client.get(reverse("settings")).status_code, 200)

    def test_owner_can_change_pet_visibility_but_not_another_users_pet(self):
        response = self.client.post(
            reverse("settings"),
            {
                "action": "update_pet_visibility",
                "pet_id": str(self.public_pet.pk),
                "visibility": "private",
            },
        )
        self.assertRedirects(response, reverse("settings"))
        self.public_pet.refresh_from_db()
        self.assertFalse(self.public_pet.is_public)

        other_pet = Pet.objects.create(
            owner=self.other,
            name="Other pet",
            species="dog",
            is_public=True,
        )
        forbidden = self.client.post(
            reverse("settings"),
            {
                "action": "update_pet_visibility",
                "pet_id": str(other_pet.pk),
                "visibility": "private",
            },
        )
        self.assertEqual(forbidden.status_code, 404)
        other_pet.refresh_from_db()
        self.assertTrue(other_pet.is_public)

    def test_blocked_account_can_be_unblocked_from_settings(self):
        UserBlock.objects.create(blocker=self.user, blocked=self.other)
        response = self.client.post(
            reverse("toggle_block", args=[self.other.username]),
            {"next": reverse("settings")},
        )
        self.assertRedirects(response, reverse("settings"))
        self.assertFalse(
            UserBlock.objects.filter(blocker=self.user, blocked=self.other).exists()
        )

    def test_account_deletion_requires_password_and_username_confirmation(self):
        invalid = self.client.post(
            reverse("settings"),
            {
                "action": "delete_account",
                "current_password": "wrong-password",
                "username_confirmation": self.user.username,
            },
        )
        self.assertEqual(invalid.status_code, 200)
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())

        invalid_name = self.client.post(
            reverse("settings"),
            {
                "action": "delete_account",
                "current_password": "Safe-test-password-123",
                "username_confirmation": "wrong-name",
            },
        )
        self.assertEqual(invalid_name.status_code, 200)
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())

    def test_account_deletion_removes_account_and_owned_content(self):
        post = Post.objects.create(
            author=self.user,
            pet=self.public_pet,
            caption="A post that belongs to this account",
        )
        response = self.client.post(
            reverse("settings"),
            {
                "action": "delete_account",
                "current_password": "Safe-test-password-123",
                "username_confirmation": self.user.username,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "account_deleted.html")
        self.assertFalse(User.objects.filter(pk=self.user.pk).exists())
        self.assertFalse(Pet.objects.filter(pk=self.public_pet.pk).exists())
        self.assertFalse(Post.objects.filter(pk=post.pk).exists())
        self.assertEqual(self.client.get(reverse("settings")).status_code, 302)


    def test_settings_page_has_section_navigation_and_two_column_layout(self):
        response = self.client.get(reverse("settings"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'class="settings-nav"')
        self.assertContains(response, 'href="#settings-account"')
        self.assertContains(response, 'href="#settings-profile"')
        self.assertContains(response, 'href="#settings-privacy"')
        self.assertContains(response, 'class="settings-card settings-card--wide"')
        self.assertContains(response, 'css/settings.css')
        self.assertContains(response, 'id="settings-top"')
        self.assertContains(response, 'history.scrollRestoration = "manual"')
        self.assertNotContains(response, 'autofocus')


    def test_profile_photo_can_be_cleared_with_explicit_checkbox(self):
        from io import BytesIO
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile

        image_buffer = BytesIO()
        Image.new("RGB", (20, 20), color=(20, 120, 80)).save(image_buffer, format="PNG")
        self.user.profile.avatar.save(
            "settings-avatar.png",
            SimpleUploadedFile(
                "settings-avatar.png",
                image_buffer.getvalue(),
                content_type="image/png",
            ),
            save=True,
        )

        response = self.client.post(
            reverse("settings"),
            {
                "action": "update_profile",
                "clear_avatar": "on",
                "bio": "A fresh bio",
            },
        )

        self.assertRedirects(response, reverse("settings"))
        self.user.profile.refresh_from_db()
        self.assertFalse(bool(self.user.profile.avatar))

    def test_settings_profile_photo_uses_custom_file_input_and_clear_control(self):
        from io import BytesIO
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile

        image_buffer = BytesIO()
        Image.new("RGB", (20, 20), color=(20, 120, 80)).save(image_buffer, format="PNG")
        self.user.profile.avatar.save(
            "settings-preview.png",
            SimpleUploadedFile(
                "settings-preview.png",
                image_buffer.getvalue(),
                content_type="image/png",
            ),
            save=True,
        )

        response = self.client.get(reverse("settings"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'class="settings-profile-form"')
        self.assertContains(response, 'class="settings-clear-avatar"')
        self.assertContains(response, "Remove current profile photo")
        self.assertNotContains(response, "Currently:")
        self.assertNotContains(response, 'name="avatar-clear"')

    def test_settings_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse("settings"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login/", response.url)



class PostVisibilityTests(TestCase):
    def setUp(self):
        self.author = User.objects.create_user(username="postauthor", password="Safe-test-password-123")
        self.follower = User.objects.create_user(username="postfollower", password="Safe-test-password-123")
        self.stranger = User.objects.create_user(username="poststranger", password="Safe-test-password-123")
        self.public_post = Post.objects.create(author=self.author, caption="Everyone can see this")
        self.followers_post = Post.objects.create(author=self.author, caption="Only followers can see this", visibility=Post.VISIBILITY_FOLLOWERS)

    def test_public_posts_are_visible_on_home_without_following(self):
        self.client.force_login(self.stranger)
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Everyone can see this")
        self.assertNotContains(response, "Only followers can see this")

    def test_followers_only_posts_appear_after_following(self):
        Follow.objects.create(follower=self.follower, following=self.author)
        self.client.force_login(self.follower)
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Everyone can see this")
        self.assertContains(response, "Only followers can see this")

    def test_public_post_detail_is_visible_to_anonymous_visitors(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("post_detail", args=[self.public_post.pk])).status_code, 200)

    def test_followers_only_post_detail_is_hidden_from_non_followers(self):
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.get(reverse("post_detail", args=[self.followers_post.pk])).status_code, 404)

    def test_followers_only_post_detail_is_visible_to_followers(self):
        Follow.objects.create(follower=self.follower, following=self.author)
        self.client.force_login(self.follower)
        self.assertEqual(self.client.get(reverse("post_detail", args=[self.followers_post.pk])).status_code, 200)

    def test_discover_api_returns_public_posts_to_anonymous_users(self):
        self.client.logout()
        response = self.client.get(reverse("post-discover"), HTTP_ACCEPT="application/json")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual([item["id"] for item in payload], [self.public_post.pk])
        self.assertEqual(payload[0]["visibility"], Post.VISIBILITY_PUBLIC)
        self.assertEqual(payload[0]["detail_url"], reverse("post_detail", args=[self.public_post.pk]))

    def test_authenticated_post_api_only_returns_posts_visible_to_viewer(self):
        api_client = APIClient()
        api_client.force_authenticate(user=self.stranger)
        response = api_client.get(reverse("post-list-create"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["id"] for item in response.json()], [self.public_post.pk])

    def test_new_post_form_defaults_to_public(self):
        self.assertEqual(PostForm(user=self.author)["visibility"].value(), Post.VISIBILITY_PUBLIC)

    def test_blocked_relationship_hides_public_post_from_home_and_detail(self):
        UserBlock.objects.create(blocker=self.stranger, blocked=self.author)
        self.client.force_login(self.stranger)
        self.assertNotContains(self.client.get(reverse("home")), "Everyone can see this")
        self.assertEqual(self.client.get(reverse("post_detail", args=[self.public_post.pk])).status_code, 404)



    def test_followers_only_media_is_not_directly_accessible_to_non_followers(self):
        self.followers_post.image.save("followers-only.png", make_test_image(), save=True)
        self.client.force_login(self.stranger)
        url = reverse("post_media", args=[self.followers_post.pk, "image"])
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_followers_only_media_is_accessible_to_followers(self):
        self.followers_post.image.save("followers-only.png", make_test_image(), save=True)
        Follow.objects.create(follower=self.follower, following=self.author)
        self.client.force_login(self.follower)
        url = reverse("post_media", args=[self.followers_post.pk, "image"])
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_profile_only_shows_public_and_followed_posts(self):
        self.client.force_login(self.stranger)
        response = self.client.get(reverse("user_profile", args=[self.author.username]))
        self.assertContains(response, "Everyone can see this")
        self.assertNotContains(response, "Only followers can see this")

    def test_followers_only_post_is_hidden_from_reels_for_non_followers(self):
        self.followers_post.video.save(
            "followers-only.mp4",
            SimpleUploadedFile("followers-only.mp4", b"video", content_type="video/mp4"),
            save=True,
        )
        self.client.force_login(self.stranger)
        response = self.client.get(reverse("reels"))
        self.assertNotContains(response, "Only followers can see this")

