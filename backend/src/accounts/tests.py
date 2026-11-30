from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient


User = get_user_model()


class RegistrationPasswordValidationTests(TestCase):
    def test_web_registration_rejects_common_password(self):
        response = self.client.post(
            reverse("register"),
            {
                "username": "newpetparent",
                "email": "parent@example.com",
                "password1": "password",
                "password2": "password",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="newpetparent").exists())
        self.assertIn("password1", response.context["form"].errors)

    def test_api_registration_rejects_common_password(self):
        response = APIClient().post(
            reverse("accounts:register"),
            {
                "username": "apipetparent",
                "email": "api@example.com",
                "password": "password",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(User.objects.filter(username="apipetparent").exists())

    def test_api_registration_accepts_a_strong_password(self):
        response = APIClient().post(
            reverse("accounts:register"),
            {
                "username": "strongpetparent",
                "email": "strong@example.com",
                "password": "MaviPati!2026_gunes",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertTrue(User.objects.filter(username="strongpetparent").exists())
