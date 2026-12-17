from unittest import mock

from django.test import TestCase


class HealthCheckTests(TestCase):
    URL = "/api/health/"

    def test_healthy_when_the_database_and_cache_answer(self):
        res = self.client.get(self.URL)  # no login: a health check must be reachable anonymously
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), {"status": "ok", "database": "ok", "cache": "ok"})

    def test_a_database_failure_is_a_503_that_leaks_nothing(self):
        with mock.patch("boondock_proj.views.connection") as connection:
            connection.cursor.side_effect = RuntimeError("password=hunter2 host=db.internal")
            res = self.client.get(self.URL)
        self.assertEqual(res.status_code, 503)
        self.assertEqual(res.json()["database"], "error")
        self.assertEqual(res.json()["status"], "error")
        self.assertNotIn("hunter2", res.content.decode())
        self.assertNotIn("db.internal", res.content.decode())

    def test_a_cache_failure_is_a_503(self):
        with mock.patch("boondock_proj.views.cache") as cache:
            cache.set.side_effect = ConnectionError("redis down")
            res = self.client.get(self.URL)
        self.assertEqual(res.status_code, 503)
        self.assertEqual(res.json()["cache"], "error")
        self.assertEqual(res.json()["database"], "ok")

    def test_only_get_is_allowed(self):
        for method in ("post", "put", "patch", "delete"):
            with self.subTest(method=method):
                self.assertEqual(getattr(self.client, method)(self.URL).status_code, 405)

    def test_the_answer_is_never_cached(self):
        self.assertIn("no-store", self.client.get(self.URL)["Cache-Control"])
