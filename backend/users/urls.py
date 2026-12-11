from django.urls import path

from .views import CsrfView, ProfileView, RegisterView

urlpatterns = [
    path("csrf/", CsrfView.as_view(), name="auth-csrf"),
    path("register/", RegisterView.as_view(), name="auth-register"),
    path("profile/", ProfileView.as_view(), name="auth-profile"),
]
