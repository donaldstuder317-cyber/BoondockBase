import tempfile
from pathlib import Path

from django.core.management import call_command
from django.test import TestCase


class SchemaTests(TestCase):
    def test_the_openapi_schema_generates_and_validates(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "openapi.yaml"
            call_command("spectacular", file=str(path), validate=True)  # raises on an invalid schema
            text = path.read_text(encoding="utf-8")
        # (The health view is plain Django, not DRF, so it is deliberately not in the schema.)
        for route in ("/api/auth/login/", "/api/basecamps/", "/api/items/", "/api/scout/discover/"):
            self.assertIn(route, text)
        self.assertIn("cookieAuth", text)
