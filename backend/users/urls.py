from django.urls import path

from .views import (
    AvatarView,
    CsrfView,
    LoginView,
    LogoutView,
    ProfileView,
    RefreshView,
    RegisterView,
)

urlpatterns = [
    path("csrf/", CsrfView.as_view(), name="auth-csrf"),
    path("register/", RegisterView.as_view(), name="auth-register"),
    path("login/", LoginView.as_view(), name="auth-login"),
    path("refresh/", RefreshView.as_view(), name="auth-refresh"),
    path("logout/", LogoutView.as_view(), name="auth-logout"),
    path("profile/", ProfileView.as_view(), name="auth-profile"),
    path("profile/avatar/", AvatarView.as_view(), name="auth-profile-avatar"),
]
