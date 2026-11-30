from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from .models import Pet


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

    def test_invalid_pet_form_stays_open_so_errors_are_visible(self):
        response = self.client.post(
            reverse("dashboard"),
            {"add_pet": "1", "name": ""},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="add-pet" open')

    def test_public_homepage_explains_core_product_features(self):
        response = self.client.get(reverse("home"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "A SOCIAL HOME FOR PETS")
        self.assertContains(response, "Create their profile")
        self.assertContains(response, "Share little moments")
        self.assertContains(response, "Find new friends")
