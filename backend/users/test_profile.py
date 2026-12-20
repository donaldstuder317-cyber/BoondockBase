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


class SpacesInUsernamesTests(APITestCase):
    """Usernames may be several words: "Trail Blazer"."""

    def setUp(self):
        cache.clear()

    def register(self, username, email="space@example.com"):
        return self.client.post(
            REGISTER_URL,
            {
                "username": username,
                "email": email,
                "password": PASSWORD,
                "password_confirm": PASSWORD,
                "default_vehicle_clearance": "tent",
            },
            format="json",
        )

    def test_register_accepts_a_username_with_spaces_and_can_log_in_with_it(self):
        res = self.register("Trail Blazer")
        self.assertEqual(res.status_code, 201)
        self.assertEqual(User.objects.get(email="space@example.com").username, "Trail Blazer")
        self.client.cookies.clear()
        login = self.client.post(
            LOGIN_URL, {"identifier": "trail blazer", "password": PASSWORD}, format="json"
        )
        self.assertEqual(login.status_code, 200)

    def test_three_words_are_fine(self):
        self.assertEqual(self.register("Big Sky Camper").status_code, 201)

    def test_doubled_spaces_and_other_symbols_are_still_rejected(self):
        for name in ("Trail  Blazer", "Trail Blazer!", "Trail\tBlazer", "Trail @ Blazer", "a b@c.com"):
            with self.subTest(name):
                res = self.register(name)
                self.assertEqual(res.status_code, 400)
                self.assertIn("username", res.data)

    def test_leading_and_trailing_spaces_are_trimmed(self):
        self.assertEqual(self.register("  Trail Blazer  ").status_code, 201)
        self.assertEqual(User.objects.get().username, "Trail Blazer")

    def test_spaced_usernames_are_unique_ignoring_case(self):
        self.assertEqual(self.register("Trail Blazer").status_code, 201)
        res = self.register("TRAIL BLAZER", email="other@example.com")
        self.assertEqual(res.status_code, 400)

    def test_profile_can_change_to_a_username_with_spaces(self):
        User.objects.create_user(username="trailblazer", email="t@example.com", password=PASSWORD)
        self.client.post(LOGIN_URL, {"identifier": "trailblazer", "password": PASSWORD}, format="json")
        res = self.client.patch(
            PROFILE_URL, {"username": "Trail Blazer", "current_password": PASSWORD}, format="json"
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(User.objects.get().username, "Trail Blazer")


class OptionalNameAtSignupTests(APITestCase):
    """Sign-up takes an optional real name (stored as display_name)."""

    def setUp(self):
        cache.clear()

    def register(self, **extra):
        data = {
            "username": "newcomer",
            "email": "new@example.com",
            "password": PASSWORD,
            "password_confirm": PASSWORD,
            "default_vehicle_clearance": "tent",
        }
        data.update(extra)
        return self.client.post(REGISTER_URL, data, format="json")

    def test_name_is_saved_and_returned_when_given(self):
        res = self.register(display_name="Alex Rivera")
        self.assertEqual(res.status_code, 201)
        self.assertEqual(User.objects.get().display_name, "Alex Rivera")
        self.assertEqual(res.data["display_name"], "Alex Rivera")

    def test_name_can_be_left_out_or_blank(self):
        self.assertEqual(self.register().status_code, 201)
        self.assertEqual(User.objects.get().display_name, "")
        self.assertEqual(
            self.register(username="second", email="two@example.com", display_name="").status_code, 201
        )

    def test_name_longer_than_sixty_characters_is_rejected(self):
        res = self.register(display_name="x" * 61)
        self.assertEqual(res.status_code, 400)
        self.assertIn("display_name", res.data)
