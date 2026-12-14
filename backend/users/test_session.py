from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APIClient, APITestCase
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken

User = get_user_model()

CSRF_URL = "/api/auth/csrf/"
LOGIN_URL = "/api/auth/login/"
REFRESH_URL = "/api/auth/refresh/"
LOGOUT_URL = "/api/auth/logout/"
PROFILE_URL = "/api/auth/profile/"
PASSWORD = "Sup3r-Secret-Pass!"
ACCESS = settings.AUTH_COOKIE_ACCESS
REFRESH = settings.AUTH_COOKIE_REFRESH


class SessionTests(APITestCase):
    def setUp(self):
        cache.clear()  # throttle counters live in Redis and must not leak between tests
        self.user = User.objects.create_user(
            username="trailblazer",
            email="trail@example.com",
            password=PASSWORD,
            default_vehicle_clearance="4x4",
        )

    def login(self, identifier="trail@example.com", password=PASSWORD):
        return self.client.post(
            LOGIN_URL, {"identifier": identifier, "password": password}, format="json"
        )

    # --- login -------------------------------------------------------------
    def test_login_with_email_sets_httponly_cookies(self):
        res = self.login()
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["username"], "trailblazer")
        self.assertNotIn("access", res.data)
        self.assertNotIn("refresh", res.data)
        for name in (ACCESS, REFRESH):
            self.assertTrue(res.cookies[name]["httponly"])

    def test_login_with_username_in_any_case(self):
        self.assertEqual(self.login(identifier="TrailBlazer").status_code, 200)

    def test_login_with_email_in_any_case(self):
        self.assertEqual(self.login(identifier="TRAIL@Example.com").status_code, 200)

    def test_wrong_password_returns_401_without_cookies(self):
        res = self.login(password="not-the-password")
        self.assertEqual(res.status_code, 401)
        self.assertEqual(res.data["detail"], "Invalid email or password")
        self.assertNotIn(ACCESS, res.cookies)

    def test_unknown_account_gets_the_same_401(self):
        res = self.login(identifier="nobody@example.com")
        self.assertEqual(res.status_code, 401)
        self.assertEqual(res.data["detail"], "Invalid email or password")

    def test_inactive_user_cannot_log_in(self):
        self.user.is_active = False
        self.user.save()
        self.assertEqual(self.login().status_code, 401)

    def test_missing_fields_return_400(self):
        res = self.client.post(LOGIN_URL, {}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("identifier", res.data)
        self.assertIn("password", res.data)

    # --- refresh -----------------------------------------------------------
    def test_refresh_rotates_the_pair_and_blacklists_the_old_token(self):
        self.login()
        old_refresh = self.client.cookies[REFRESH].value
        res = self.client.post(REFRESH_URL)
        self.assertEqual(res.status_code, 200)
        self.assertNotEqual(res.cookies[REFRESH].value, old_refresh)
        self.assertEqual(BlacklistedToken.objects.count(), 1)

    def test_replaying_a_rotated_refresh_token_is_rejected(self):
        self.login()
        old_refresh = self.client.cookies[REFRESH].value
        self.client.post(REFRESH_URL)
        self.client.cookies[REFRESH] = old_refresh  # attacker replays the old token
        res = self.client.post(REFRESH_URL)
        self.assertEqual(res.status_code, 401)
        self.assertEqual(res.cookies[REFRESH].value, "")  # and the cookies are cleared

    def test_refresh_without_a_cookie_returns_401(self):
        self.assertEqual(self.client.post(REFRESH_URL).status_code, 401)

    # --- logout ------------------------------------------------------------
    def test_logout_blacklists_refresh_token_and_clears_cookies(self):
        self.login()
        refresh = self.client.cookies[REFRESH].value
        res = self.client.post(LOGOUT_URL)
        self.assertEqual(res.status_code, 204)
        self.assertEqual(BlacklistedToken.objects.count(), 1)
        for name in (ACCESS, REFRESH):
            self.assertEqual(res.cookies[name]["max-age"], 0)
        self.client.cookies[REFRESH] = refresh  # the old token can't be used again
        self.assertEqual(self.client.post(REFRESH_URL).status_code, 401)

    def test_logout_without_cookies_is_still_204(self):
        self.assertEqual(self.client.post(LOGOUT_URL).status_code, 204)

    def test_logout_requires_a_csrf_token(self):
        client = APIClient(enforce_csrf_checks=True)
        self.assertEqual(client.post(LOGOUT_URL).status_code, 403)

    def test_logout_succeeds_with_a_csrf_token(self):
        client = APIClient(enforce_csrf_checks=True)
        client.get(CSRF_URL)
        token = client.cookies["csrftoken"].value
        res = client.post(LOGOUT_URL, HTTP_X_CSRFTOKEN=token)
        self.assertEqual(res.status_code, 204)

    def test_profile_is_unavailable_after_logout(self):
        self.login()
        self.assertEqual(self.client.get(PROFILE_URL).status_code, 200)
        self.client.post(LOGOUT_URL)
        self.assertEqual(self.client.get(PROFILE_URL).status_code, 401)
