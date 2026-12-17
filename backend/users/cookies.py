from django.conf import settings
from rest_framework_simplejwt.tokens import RefreshToken


def set_auth_cookies(response, user):
    """Issue a fresh JWT pair and attach both tokens as HttpOnly cookies."""
    refresh = RefreshToken.for_user(user)
    access = refresh.access_token
    common = {
        "httponly": True,
        "secure": settings.AUTH_COOKIE_SECURE,
        "samesite": settings.AUTH_COOKIE_SAMESITE,
    }
    response.set_cookie(
        settings.AUTH_COOKIE_ACCESS,
        str(access),
        max_age=int(settings.SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"].total_seconds()),
        path="/",
        **common,
    )
    response.set_cookie(
        settings.AUTH_COOKIE_REFRESH,
        str(refresh),
        max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
        path="/api/auth/",  # refresh token is only sent to auth endpoints
        **common,
    )
    return response


def clear_auth_cookies(response):
    """Expire both auth cookies. Path and SameSite must match how they were set."""
    response.delete_cookie(
        settings.AUTH_COOKIE_ACCESS, path="/", samesite=settings.AUTH_COOKIE_SAMESITE
    )
    response.delete_cookie(
        settings.AUTH_COOKIE_REFRESH, path="/api/auth/", samesite=settings.AUTH_COOKIE_SAMESITE
    )
    return response
