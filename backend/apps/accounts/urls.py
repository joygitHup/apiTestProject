from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from apps.accounts.views import (
    ChangePasswordView,
    LoginView,
    LogoutView,
    MeView,
    RoleViewSet,
    UserViewSet,
)
from apps.accounts.sso_views import (
    SsoAuthorizeView,
    SsoCallbackView,
    SsoConfigView,
    SsoExchangeView,
)

app_name = "accounts"

router = DefaultRouter()
router.register("users", UserViewSet, basename="user")
router.register("roles", RoleViewSet, basename="role")

urlpatterns = [
    path("login/", LoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("refresh/", TokenRefreshView.as_view(), name="refresh"),
    path("me/", MeView.as_view(), name="me"),
    path("change-password/", ChangePasswordView.as_view(), name="change-password"),
    # 统一身份认证（OIDC 授权码 + PKCE）
    path("sso/config/", SsoConfigView.as_view(), name="sso-config"),
    path("sso/authorize/", SsoAuthorizeView.as_view(), name="sso-authorize"),
    path("sso/callback/", SsoCallbackView.as_view(), name="sso-callback"),
    path("sso/exchange/", SsoExchangeView.as_view(), name="sso-exchange"),
    path("", include(router.urls)),
]
