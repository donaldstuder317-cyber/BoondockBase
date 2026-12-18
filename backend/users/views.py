import logging
import uuid

from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.core.files.storage import default_storage
from django.db import transaction
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import status
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.settings import api_settings as jwt_settings
from rest_framework_simplejwt.tokens import RefreshToken

from .authentication import enforce_csrf
from .cookies import clear_auth_cookies, set_auth_cookies
from .throttles import LoginIdentifierThrottle
from .serializers import (
    AvatarUploadSerializer,
    LoginSerializer,
    ProfileUpdateSerializer,
    RegisterSerializer,
    UserSerializer,
)

User = get_user_model()
logger = logging.getLogger(__name__)


@method_decorator(never_cache, name="dispatch")  # a cached response would skip Set-Cookie
@method_decorator(ensure_csrf_cookie, name="dispatch")
@extend_schema_view(get=extend_schema(summary="Set the CSRF cookie", auth=[],
                                      responses={200: OpenApiResponse(description="csrftoken cookie set")}))
class CsrfView(APIView):
    """GET sets the csrftoken cookie so the frontend can send X-CSRFToken on unsafe requests."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        return Response({"detail": "CSRF cookie set"})

@extend_schema_view(post=extend_schema(summary="Create an account and sign in", auth=[],
    request=RegisterSerializer,
    responses={201: UserSerializer, 400: OpenApiResponse(description="Validation error")}))
class RegisterView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "register"

    def post(self, request):
        enforce_csrf(request)  # authentication_classes is empty, so DRF won't do this for us
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        response = Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)
        return set_auth_cookies(response, user)


@extend_schema_view(post=extend_schema(summary="Sign in with email or username", auth=[],
    request=LoginSerializer,
    responses={200: UserSerializer, 401: OpenApiResponse(description="Invalid email or password"),
    429: OpenApiResponse(description="Too many attempts")}))
class LoginView(APIView):
    """Sign in with email OR username. Tokens are returned only as HttpOnly cookies."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle, LoginIdentifierThrottle]
    throttle_scope = "login"

    def post(self, request):
        enforce_csrf(request)  # blocks login CSRF (forcing a victim into the attacker's account)
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        identifier = serializer.validated_data["identifier"].strip()
        password = serializer.validated_data["password"]

        found = (
            User.objects.filter(email__iexact=identifier).first()
            or User.objects.filter(username__iexact=identifier).first()
        )
        if found is None:
            User().set_password(password)  # burn comparable time so timing doesn't reveal "no such user"
            user = None
        else:
            # authenticate() also rejects inactive accounts
            user = authenticate(request, username=found.get_username(), password=password)

        if user is None:
            # Return directly: raising AuthenticationFailed here would become a 403 because
            # this view has no authenticator to supply a WWW-Authenticate header.
            return Response(
                {"detail": "Invalid email or password"}, status=status.HTTP_401_UNAUTHORIZED
            )

        response = Response(UserSerializer(user).data)
        return set_auth_cookies(response, user)



@extend_schema_view(post=extend_schema(summary="Rotate the session cookies", auth=[], request=None,
    responses={200: UserSerializer, 401: OpenApiResponse(description="Session expired")}))
class RefreshView(APIView):
    """Rotate the session: blacklist the old refresh token and issue a brand-new pair."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "refresh"

    def post(self, request):
        enforce_csrf(request)
        raw_token = request.COOKIES.get(settings.AUTH_COOKIE_REFRESH)
        if not raw_token:
            return Response({"detail": "Not authenticated"}, status=status.HTTP_401_UNAUTHORIZED)

        try:
            old_token = RefreshToken(raw_token)  # checks signature, expiry AND the blacklist
            user = User.objects.get(pk=old_token[jwt_settings.USER_ID_CLAIM], is_active=True)
        except (TokenError, User.DoesNotExist):
            response = Response(
                {"detail": "Session expired"}, status=status.HTTP_401_UNAUTHORIZED
            )
            return clear_auth_cookies(response)

        old_token.blacklist()  # one-time use: a stolen copy of the old token is now worthless
        response = Response(UserSerializer(user).data)
        return set_auth_cookies(response, user)


@extend_schema_view(post=extend_schema(summary="Sign out (blacklists the refresh token)", auth=[], request=None,
    responses={204: OpenApiResponse(description="Signed out")}))
class LogoutView(APIView):
    """Blacklist the refresh token server-side and clear both cookies. Always ends with 204."""

    permission_classes = [AllowAny]  # must work even if the access token has already expired
    authentication_classes = []

    def post(self, request):
        enforce_csrf(request)
        raw_token = request.COOKIES.get(settings.AUTH_COOKIE_REFRESH)
        if raw_token:
            try:
                RefreshToken(raw_token).blacklist()
            except TokenError:
                pass  # already expired or blacklisted: nothing left to revoke
        response = Response(status=status.HTTP_204_NO_CONTENT)
        return clear_auth_cookies(response)


@extend_schema_view(
    get=extend_schema(summary="My profile", responses=UserSerializer),
    patch=extend_schema(summary="Update my profile", request=ProfileUpdateSerializer, responses=UserSerializer),
)
class ProfileView(APIView):
    """The authenticated user's own profile. There is no id in the URL, so no one else's is reachable."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "profile"

    def get(self, request):
        return Response(UserSerializer(request.user).data)

    def patch(self, request):
        serializer = ProfileUpdateSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(UserSerializer(user).data)


def _remove_file(name):
    """Best effort: a leftover old photo is untidy, but must never fail the request."""
    if not name:
        return
    try:
        default_storage.delete(name)
    except OSError:
        logger.warning("Could not delete old avatar file")


@extend_schema_view(
    post=extend_schema(
        summary="Upload a profile photo (replaces the current one)",
        request={"multipart/form-data": AvatarUploadSerializer},
        responses={200: UserSerializer, 400: OpenApiResponse(description="Not a usable image"),
                   429: OpenApiResponse(description="Too many uploads")},
    ),
    delete=extend_schema(summary="Remove my profile photo", responses={204: OpenApiResponse(description="Removed")}),
)
class AvatarView(APIView):
    """POST a photo (multipart, field `avatar`) or DELETE it. Always the signed-in user's own."""

    parser_classes = [MultiPartParser]  # a photo upload is never JSON
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "avatar_write"

    def post(self, request):
        serializer = AvatarUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_name = None
        with transaction.atomic():
            # Lock the user row so two simultaneous uploads take turns and each sees the real "old" file.
            user = User.objects.select_for_update().get(pk=request.user.pk)
            old_name = user.avatar.name
            # A random, server-chosen name: nothing the user typed ever reaches the file system.
            user.avatar.save(f"{uuid.uuid4().hex}.jpg", serializer.validated_data["avatar"], save=False)
            new_name = user.avatar.name
            try:
                user.save(update_fields=["avatar"])
            except Exception:
                _remove_file(new_name)  # don't leave an orphan if the database write fails
                raise
        _remove_file(old_name)
        return Response(UserSerializer(user).data)

    def delete(self, request):
        user = request.user
        old_name = user.avatar.name
        user.avatar = ""
        user.save(update_fields=["avatar"])
        _remove_file(old_name)
        return Response(status=status.HTTP_204_NO_CONTENT)
