"""Security regression tests: CSRF on every cookie-backed endpoint, throttling, identity-change
re-auth, case-insensitive DB uniqueness, cookie attributes and dead-session handling."""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.test import override_settings
from rest_framework.test import APIClient, APITestCase

User = get_user_model()

CSRF_URL = "/api/auth/csrf/"
LOGIN_URL = "/api/auth/login/"
REGISTER_URL = "/api/auth/register/"
REFRESH_URL = "/api/auth/refresh/"
LOGOUT_URL = "/api/auth/logout/"
PROFILE_URL = "/api/auth/profile/"
PASSWORD = "Sup3r-Secret-Pass!"
ACCESS = settings.AUTH_COOKIE_ACCESS
REFRESH = settings.AUTH_COOKIE_REFRESH


def register_payload(**overrides):
    data = {
        "username": "newcomer",
        "email": "new@example.com",
        "password": PASSWORD,
        "password_confirm": PASSWORD,
        "default_vehicle_clearance": "tent",
    }
    data.update(overrides)
    return data


class SecurityBase(APITestCase):
    def setUp(self):
        cache.clear()  # throttle counters live in Redis and must not leak between tests
        self.user = User.objects.create_user(
            username="trailblazer", email="trail@example.com", password=PASSWORD
        )

    def csrf_client(self):
        """A client that enforces CSRF like a browser: it must fetch the cookie and echo it back."""
        client = APIClient(enforce_csrf_checks=True)
        client.get(CSRF_URL)
        client.defaults["HTTP_X_CSRFTOKEN"] = client.cookies["csrftoken"].value
        return client

    def logged_in_csrf_client(self):
        client = self.csrf_client()
        res = client.post(
            LOGIN_URL, {"identifier": "trailblazer", "password": PASSWORD}, format="json"
        )
        assert res.status_code == 200, res.content
        return client


class CsrfTests(SecurityBase):
    def test_login_without_csrf_token_is_forbidden(self):
        client = APIClient(enforce_csrf_checks=True)
        res = client.post(
            LOGIN_URL, {"identifier": "trailblazer", "password": PASSWORD}, format="json"
        )
        self.assertEqual(res.status_code, 403)
        self.assertNotIn(ACCESS, res.cookies)

    def test_login_with_csrf_token_works(self):
        client = self.csrf_client()
        res = client.post(
            LOGIN_URL, {"identifier": "trailblazer", "password": PASSWORD}, format="json"
        )
        self.assertEqual(res.status_code, 200)

    def test_register_without_csrf_token_is_forbidden(self):
        client = APIClient(enforce_csrf_checks=True)
        res = client.post(REGISTER_URL, register_payload(), format="json")
        self.assertEqual(res.status_code, 403)
        self.assertFalse(User.objects.filter(username="newcomer").exists())

    def test_register_with_csrf_token_works(self):
        res = self.csrf_client().post(REGISTER_URL, register_payload(), format="json")
        self.assertEqual(res.status_code, 201)

    def test_refresh_without_csrf_token_is_forbidden(self):
        client = self.logged_in_csrf_client()
        del client.defaults["HTTP_X_CSRFTOKEN"]
        self.assertEqual(client.post(REFRESH_URL).status_code, 403)

    def test_logout_without_csrf_token_is_forbidden(self):
        client = self.logged_in_csrf_client()
        del client.defaults["HTTP_X_CSRFTOKEN"]
        self.assertEqual(client.post(LOGOUT_URL).status_code, 403)

    def test_profile_patch_without_csrf_token_is_forbidden(self):
        client = self.logged_in_csrf_client()
        del client.defaults["HTTP_X_CSRFTOKEN"]
        res = client.patch(PROFILE_URL, {"display_name": "Hax"}, format="json")
        self.assertEqual(res.status_code, 403)
        self.user.refresh_from_db()
        self.assertEqual(self.user.display_name, "")

    def test_profile_patch_with_csrf_token_works(self):
        client = self.logged_in_csrf_client()
        res = client.patch(PROFILE_URL, {"display_name": "Trail Boss"}, format="json")
        self.assertEqual(res.status_code, 200)

    def test_csrf_endpoint_is_not_cacheable(self):
        res = self.client.get(CSRF_URL)
        self.assertIn("no-store", res["Cache-Control"])


class ThrottleTests(SecurityBase):
    def attempt(self, identifier="trailblazer", password="wrong-password", client=None):
        return (client or self.client).post(
            LOGIN_URL, {"identifier": identifier, "password": password}, format="json"
        )

    def test_login_is_throttled_per_ip(self):
        for i in range(5):
            self.assertEqual(self.attempt(identifier=f"user{i}").status_code, 401)
        self.assertEqual(self.attempt(identifier="user-again").status_code, 429)

    def test_login_is_throttled_per_identifier_across_ips(self):
        for i in range(10):
            client = APIClient(REMOTE_ADDR=f"10.0.0.{i}")
            self.assertEqual(self.attempt(client=client).status_code, 401)
        fresh_ip = APIClient(REMOTE_ADDR="10.9.9.9")
        self.assertEqual(self.attempt(client=fresh_ip).status_code, 429)
        # A correct password is blocked too: the lockout can't be used to confirm a guess.
        self.assertEqual(self.attempt(password=PASSWORD, client=fresh_ip).status_code, 429)

    def test_register_is_throttled(self):
        for i in range(10):
            res = self.client.post(
                REGISTER_URL,
                register_payload(username=f"camper{i}", email=f"c{i}@example.com"),
                format="json",
            )
            self.assertEqual(res.status_code, 201)
        res = self.client.post(
            REGISTER_URL, register_payload(username="one-more", email="x@example.com"), format="json"
        )
        self.assertEqual(res.status_code, 429)

    def test_profile_is_throttled(self):
        self.attempt(password=PASSWORD)  # log in (1 login attempt)
        codes = [self.client.get(PROFILE_URL).status_code for _ in range(31)]
        self.assertEqual(codes[:30], [200] * 30)
        self.assertEqual(codes[30], 429)


class IdentityChangeTests(SecurityBase):
    def setUp(self):
        super().setUp()
        self.client.post(
            LOGIN_URL, {"identifier": "trailblazer", "password": PASSWORD}, format="json"
        )

    def patch(self, **data):
        return self.client.patch(PROFILE_URL, data, format="json")

    def test_email_change_requires_current_password(self):
        res = self.patch(email="new@example.com")
        self.assertEqual(res.status_code, 400)
        self.assertIn("current_password", res.data)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "trail@example.com")

    def test_username_change_requires_current_password(self):
        res = self.patch(username="renamed")
        self.assertEqual(res.status_code, 400)
        self.assertIn("current_password", res.data)

    def test_wrong_current_password_is_rejected(self):
        res = self.patch(email="new@example.com", current_password="nope")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(str(res.data["current_password"][0]), "Incorrect password")

    def test_correct_current_password_allows_the_change(self):
        res = self.patch(email="New@Example.com", current_password=PASSWORD)
        self.assertEqual(res.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "new@example.com")
        self.assertNotIn("current_password", res.data)

    def test_non_identity_fields_need_no_password(self):
        res = self.patch(display_name="Trail Boss", default_vehicle_clearance="awd")
        self.assertEqual(res.status_code, 200)

    def test_resubmitting_unchanged_identity_needs_no_password(self):
        res = self.patch(username="TrailBlazer", email="trail@example.com")
        self.assertEqual(res.status_code, 200)


class UsernameAndUniquenessTests(SecurityBase):
    def test_register_rejects_email_shaped_username(self):
        res = self.client.post(
            REGISTER_URL, register_payload(username="victim@example.com"), format="json"
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("username", res.data)

    def test_profile_rejects_email_shaped_username(self):
        self.client.post(
            LOGIN_URL, {"identifier": "trailblazer", "password": PASSWORD}, format="json"
        )
        res = self.client.patch(
            PROFILE_URL,
            {"username": "a@b.com", "current_password": PASSWORD},
            format="json",
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("username", res.data)

    def test_database_rejects_username_differing_only_by_case(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user(username="TRAILBLAZER", email="other@example.com")

    def test_database_rejects_email_differing_only_by_case(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user(username="other", email="TRAIL@example.com")

    def test_integrity_error_during_register_becomes_400_not_500(self):
        from unittest.mock import patch

        with patch.object(User.objects, "create_user", side_effect=IntegrityError):
            res = self.client.post(REGISTER_URL, register_payload(), format="json")
        self.assertEqual(res.status_code, 400)

    def test_overlong_login_password_is_rejected(self):
        res = self.client.post(
            LOGIN_URL, {"identifier": "trailblazer", "password": "x" * 5000}, format="json"
        )
        self.assertEqual(res.status_code, 400)


class SessionHardeningTests(SecurityBase):
    def test_invalid_access_cookie_returns_401(self):
        self.client.cookies[ACCESS] = "not-a-jwt"
        self.assertEqual(self.client.get(PROFILE_URL).status_code, 401)

    def test_deactivated_user_access_cookie_returns_401(self):
        self.client.post(
            LOGIN_URL, {"identifier": "trailblazer", "password": PASSWORD}, format="json"
        )
        self.user.is_active = False
        self.user.save()
        self.assertEqual(self.client.get(PROFILE_URL).status_code, 401)

    def test_refresh_cookie_is_scoped_and_lax(self):
        res = self.client.post(
            LOGIN_URL, {"identifier": "trailblazer", "password": PASSWORD}, format="json"
        )
        self.assertEqual(res.cookies[REFRESH]["path"], "/api/auth/")
        for name in (ACCESS, REFRESH):
            self.assertEqual(res.cookies[name]["samesite"], "Lax")
            self.assertTrue(res.cookies[name]["httponly"])

    @override_settings(AUTH_COOKIE_SECURE=True)
    def test_cookies_are_secure_when_configured_for_production(self):
        res = self.client.post(
            LOGIN_URL, {"identifier": "trailblazer", "password": PASSWORD}, format="json"
        )
        for name in (ACCESS, REFRESH):
            self.assertTrue(res.cookies[name]["secure"])


class RefreshHardeningTests(SecurityBase):
    """Refresh edge cases and its rate limit (review finding: these paths had no tests)."""

    def refresh_with(self, token):
        client = self.csrf_client()
        client.cookies[REFRESH] = token
        return client.post(REFRESH_URL)

    def test_refresh_is_throttled(self):
        client = self.csrf_client()
        codes = [client.post(REFRESH_URL).status_code for _ in range(31)]
        self.assertEqual(codes[:30], [401] * 30)
        self.assertEqual(codes[30], 429)

    def test_a_tampered_refresh_token_is_rejected_and_cookies_are_cleared(self):
        from rest_framework_simplejwt.tokens import RefreshToken

        token = str(RefreshToken.for_user(self.user))
        res = self.refresh_with(token[:-3] + ("AAA" if not token.endswith("AAA") else "BBB"))
        self.assertEqual(res.status_code, 401)
        self.assertEqual(res.cookies[REFRESH].value, "")

    def test_an_expired_refresh_token_is_rejected(self):
        from datetime import timedelta

        from rest_framework_simplejwt.tokens import RefreshToken

        token = RefreshToken.for_user(self.user)
        token.set_exp(lifetime=-timedelta(minutes=5))
        self.assertEqual(self.refresh_with(str(token)).status_code, 401)

    def test_a_deactivated_users_refresh_token_is_rejected(self):
        from rest_framework_simplejwt.tokens import RefreshToken

        token = str(RefreshToken.for_user(self.user))
        self.user.is_active = False
        self.user.save()
        self.assertEqual(self.refresh_with(token).status_code, 401)
