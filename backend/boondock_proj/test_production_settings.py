import importlib
import os
from unittest import mock

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase

PRODUCTION = {
    "DEBUG": "false",
    "DJANGO_SECRET_KEY": "p" * 60,
    "ALLOWED_HOSTS": "boondockbase.example",
    "FRONTEND_ORIGINS": "https://boondockbase.example",
    "OVERPASS_URLS": "https://overpass.example/api/interpreter",
}


class ProductionSettingsTests(SimpleTestCase):
    """Reloads the settings module under different environments, then restores it."""

    def load(self, **overrides):
        with mock.patch.dict(os.environ, {**PRODUCTION, **overrides}):
            from boondock_proj import settings as project_settings

            return importlib.reload(project_settings)

    def tearDown(self):
        from boondock_proj import settings as project_settings

        importlib.reload(project_settings)

    def test_production_turns_on_every_security_setting(self):
        s = self.load()
        self.assertEqual(s.SECURE_PROXY_SSL_HEADER, ("HTTP_X_FORWARDED_PROTO", "https"))
        self.assertTrue(s.SECURE_SSL_REDIRECT)
        self.assertGreater(s.SECURE_HSTS_SECONDS, 0)
        self.assertTrue(s.SESSION_COOKIE_SECURE)
        self.assertTrue(s.CSRF_COOKIE_SECURE)
        self.assertTrue(s.AUTH_COOKIE_SECURE)
        self.assertEqual(s.X_FRAME_OPTIONS, "DENY")
        self.assertTrue(s.SECURE_CONTENT_TYPE_NOSNIFF)

    def test_the_health_check_is_exempt_from_the_https_redirect(self):
        self.assertEqual(self.load().SECURE_REDIRECT_EXEMPT, [r"^api/health/$"])

    def test_development_does_not_force_https(self):
        s = self.load(DEBUG="true", DJANGO_SECRET_KEY="dev-key")
        self.assertFalse(getattr(s, "SECURE_SSL_REDIRECT", False))
        self.assertFalse(s.AUTH_COOKIE_SECURE)

    def test_unsafe_production_configuration_refuses_to_start(self):
        unsafe = {
            "a short secret key": {"DJANGO_SECRET_KEY": "short"},
            "a default Django secret key": {"DJANGO_SECRET_KEY": "django-insecure-" + "x" * 60},
            "no allowed hosts": {"ALLOWED_HOSTS": ""},
            "a plain-http frontend origin": {"FRONTEND_ORIGINS": "http://boondockbase.example"},
        }
        for name, override in unsafe.items():
            with self.subTest(name), self.assertRaises(ImproperlyConfigured):
                self.load(**override)

    def test_an_unknown_log_level_is_rejected(self):
        with self.assertRaises(ImproperlyConfigured):
            self.load(LOG_LEVEL="LOUD")

    def test_the_https_redirect_can_be_switched_off_for_a_local_production_run(self):
        self.assertFalse(self.load(SECURE_SSL_REDIRECT="false").SECURE_SSL_REDIRECT)
