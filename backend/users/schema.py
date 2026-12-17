from django.conf import settings
from drf_spectacular.extensions import OpenApiAuthenticationExtension


class CookieJWTScheme(OpenApiAuthenticationExtension):
    """Tells the API docs that our auth is a cookie, not the Bearer header simplejwt assumes."""

    target_class = "users.authentication.CookieJWTAuthentication"
    name = "cookieAuth"

    def get_security_definition(self, auto_schema):
        return {
            "type": "apiKey",
            "in": "cookie",
            "name": settings.AUTH_COOKIE_ACCESS,
            "description": "HttpOnly access-token cookie set by login or register. "
            "Unsafe requests (POST, PUT, PATCH, DELETE) must also send an X-CSRFToken header.",
        }
