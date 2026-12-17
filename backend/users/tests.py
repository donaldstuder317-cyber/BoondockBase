from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APITestCase

User = get_user_model()

CSRF_URL = "/api/auth/csrf/"
REGISTER_URL = "/api/auth/register/"
PROFILE_URL = "/api/auth/profile/"


class RegisterTests(APITestCase):
    def setUp(self):
        cache.clear()  # throttle counters live in Redis and must not leak between tests

    def payload(self, **overrides):
        data = {
            "username": "trailblazer",
            "email": "trail@example.com",
            "password": "Sup3r-Secret-Pass!",
            "password_confirm": "Sup3r-Secret-Pass!",
            "default_vehicle_clearance": "4x4",
        }
        data.update(overrides)
        return data

    def test_register_creates_hashed_user_with_clearance(self):
        res = self.client.post(REGISTER_URL, self.payload(), format="json")
        self.assertEqual(res.status_code, 201)
        user = User.objects.get(username="trailblazer")
        self.assertEqual(user.default_vehicle_clearance, "4x4")
        self.assertNotEqual(user.password, "Sup3r-Secret-Pass!")
        self.assertTrue(user.check_password("Sup3r-Secret-Pass!"))
        self.assertNotIn("password", res.data)

    def test_tokens_are_httponly_cookies_not_in_body(self):
        res = self.client.post(REGISTER_URL, self.payload(), format="json")
        self.assertNotIn("access", res.data)
        self.assertNotIn("refresh", res.data)
        for name in (settings.AUTH_COOKIE_ACCESS, settings.AUTH_COOKIE_REFRESH):
            self.assertIn(name, res.cookies)
            self.assertTrue(res.cookies[name]["httponly"])

    def test_duplicate_username_is_rejected_case_insensitively(self):
        self.client.post(REGISTER_URL, self.payload(), format="json")
        res = self.client.post(
            REGISTER_URL,
            self.payload(username="TrailBlazer", email="other@example.com"),
            format="json",
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("username", res.data)

    def test_duplicate_email_is_rejected_case_insensitively(self):
        self.client.post(REGISTER_URL, self.payload(), format="json")
        res = self.client.post(
            REGISTER_URL,
            self.payload(username="another", email="TRAIL@example.com"),
            format="json",
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("email", res.data)

    def test_mismatched_passwords_are_rejected(self):
        res = self.client.post(
            REGISTER_URL, self.payload(password_confirm="Different-Pass-1!"), format="json"
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("password_confirm", res.data)
        self.assertFalse(User.objects.exists())

    def test_weak_password_is_rejected(self):
        res = self.client.post(
            REGISTER_URL,
            self.payload(password="12345678", password_confirm="12345678"),
            format="json",
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("password", res.data)

    def test_invalid_vehicle_clearance_is_rejected(self):
        res = self.client.post(
            REGISTER_URL, self.payload(default_vehicle_clearance="bicycle"), format="json"
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("default_vehicle_clearance", res.data)


class ProfileAndCsrfTests(APITestCase):
    def test_profile_requires_authentication(self):
        self.assertEqual(self.client.get(PROFILE_URL).status_code, 401)

    def test_profile_works_after_register_using_cookie(self):
        self.client.post(
            REGISTER_URL,
            {
                "username": "trailblazer",
                "email": "trail@example.com",
                "password": "Sup3r-Secret-Pass!",
                "password_confirm": "Sup3r-Secret-Pass!",
                "default_vehicle_clearance": "awd",
            },
            format="json",
        )
        res = self.client.get(PROFILE_URL)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["username"], "trailblazer")
        self.assertEqual(res.data["default_vehicle_clearance"], "awd")
        self.assertNotIn("password", res.data)

    def test_csrf_endpoint_sets_cookie(self):
        res = self.client.get(CSRF_URL)
        self.assertEqual(res.status_code, 200)
        self.assertIn("csrftoken", res.cookies)
