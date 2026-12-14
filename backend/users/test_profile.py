from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APIClient, APITestCase

User = get_user_model()

LOGIN_URL = "/api/auth/login/"
PROFILE_URL = "/api/auth/profile/"
REGISTER_URL = "/api/auth/register/"
PASSWORD = "Sup3r-Secret-Pass!"


class ProfileTests(APITestCase):
    def setUp(self):
        cache.clear()  # throttle counters live in Redis and must not leak between tests
        self.user = User.objects.create_user(
            username="trailblazer", email="trail@example.com", password=PASSWORD
        )
        self.other = User.objects.create_user(
            username="ridgerunner", email="ridge@example.com", password=PASSWORD
        )
        self.client.post(
            LOGIN_URL, {"identifier": "trailblazer", "password": PASSWORD}, format="json"
        )

    def patch(self, **data):
        data.setdefault("current_password", PASSWORD)  # needed whenever username/email change
        return self.client.patch(PROFILE_URL, data, format="json")

    def test_get_includes_display_name_and_placeholder_counts(self):
        res = self.client.get(PROFILE_URL)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["display_name"], "")
        self.assertEqual(res.data["basecamp_count"], 0)
        self.assertEqual(res.data["gear_item_count"], 0)

    def test_patch_persists_changes(self):
        res = self.patch(
            display_name="Trail Boss",
            email="new@example.com",
            default_vehicle_clearance="camper_van",
        )
        self.assertEqual(res.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.display_name, "Trail Boss")
        self.assertEqual(self.user.email, "new@example.com")
        self.assertEqual(self.user.default_vehicle_clearance, "camper_van")

    def test_email_is_stored_lowercase(self):
        self.patch(email="MiXed@Example.com")
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "mixed@example.com")

    def test_saving_your_own_current_values_is_not_a_duplicate(self):
        res = self.patch(username="trailblazer", email="trail@example.com")
        self.assertEqual(res.status_code, 200)

    def test_duplicate_username_is_rejected_case_insensitively(self):
        res = self.patch(username="RIDGERUNNER")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(str(res.data["username"][0]), "Already in use")

    def test_duplicate_email_is_rejected(self):
        res = self.patch(email="Ridge@example.com")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(str(res.data["email"][0]), "Already in use")

    def test_invalid_email_is_rejected_with_friendly_message(self):
        res = self.patch(email="not-an-email")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(str(res.data["email"][0]), "Enter a valid email address")

    def test_invalid_vehicle_clearance_is_rejected(self):
        res = self.patch(default_vehicle_clearance="bicycle")
        self.assertEqual(res.status_code, 400)
        self.assertIn("default_vehicle_clearance", res.data)

    def test_protected_fields_are_ignored(self):
        res = self.patch(is_staff=True, is_superuser=True, password="Hacked-Pass-123!")
        self.assertEqual(res.status_code, 200)
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_staff)
        self.assertFalse(self.user.is_superuser)
        self.assertTrue(self.user.check_password(PASSWORD))

    def test_profile_requires_authentication(self):
        res = APIClient().patch(PROFILE_URL, {"display_name": "x"}, format="json")
        self.assertEqual(res.status_code, 401)

    def test_put_is_not_allowed(self):
        res = self.client.put(PROFILE_URL, {"display_name": "x"}, format="json")
        self.assertEqual(res.status_code, 405)

    def test_patch_only_touches_the_logged_in_users_record(self):
        self.patch(display_name="Mine")
        self.other.refresh_from_db()
        self.assertEqual(self.other.display_name, "")


class UsernameRuleTests(APITestCase):
    """Regression tests for the Phase 1 gap: invalid username characters were accepted."""

    def setUp(self):
        cache.clear()

    def test_register_rejects_invalid_username_characters(self):
        res = self.client.post(
            REGISTER_URL,
            {
                "username": "bad name!",
                "email": "bad@example.com",
                "password": PASSWORD,
                "password_confirm": PASSWORD,
                "default_vehicle_clearance": "tent",
            },
            format="json",
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("username", res.data)

    def test_profile_rejects_invalid_username_characters(self):
        User.objects.create_user(username="trailblazer", email="t@example.com", password=PASSWORD)
        self.client.post(
            LOGIN_URL, {"identifier": "trailblazer", "password": PASSWORD}, format="json"
        )
        res = self.client.patch(PROFILE_URL, {"username": "bad name!"}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("username", res.data)
