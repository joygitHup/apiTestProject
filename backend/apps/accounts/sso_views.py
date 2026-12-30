"""统一身份认证接口：配置、发起授权、IdP 回调、票据换取平台令牌。"""
from urllib.parse import urlencode

from django.conf import settings
from django.http import HttpResponseRedirect
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts import sso
from apps.accounts.serializers import LoginSerializer, ProfileSerializer
from apps.common.security import client_ip


def _error_redirect(origin: str, message: str) -> HttpResponseRedirect:
    """回到登录页并带上可展示的错误原因。"""
    query = urlencode({"sso_error": message})
    return HttpResponseRedirect(f"{origin or settings.SSO_FRONTEND_BASE_URL}/login?{query}")


class SsoConfigView(APIView):
    """登录页读取：是否启用统一身份认证，以及入口文案。"""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request):
        return Response(
            {
                "enabled": sso.enabled(),
                "provider_name": settings.SSO_PROVIDER_NAME,
                "force_sso": bool(settings.SSO_FORCE_SSO),
                "auto_create_user": bool(settings.SSO_AUTO_CREATE_USER),
            }
        )


class SsoAuthorizeView(APIView):
    """生成 IdP 授权地址（state + PKCE 由后端保管）。"""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request):
        try:
            url = sso.build_authorize_url(
                request.query_params.get("origin"),
                request.query_params.get("next"),
            )
        except sso.SsoError as exc:
            return Response({"message": str(exc)}, status=400)
        return Response({"authorize_url": url})


class SsoCallbackView(APIView):
    """IdP 授权回调：校验 state、换取 token、开通账号后带票据回跳前端。"""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request):
        params = request.query_params
        ip = client_ip(request)
        origin = sso.resolve_origin(None)
        state = None
        try:
            state = sso.consume_state(params.get("state") or "")
            origin = state.origin or origin
            if params.get("error"):
                raise sso.SsoError(
                    params.get("error_description")
                    or f"统一身份认证返回错误：{params.get('error')}"
                )
            code = params.get("code") or ""
            if not code:
                raise sso.SsoError("未收到授权码，请重新发起登录")

            token = sso.exchange_code(code, state)
            access_token = token.get("access_token") or ""
            if not access_token:
                raise sso.SsoError("统一身份认证未返回 access_token")
            if token.get("id_token"):
                sso.verify_id_token(token["id_token"], state)

            profile = sso.fetch_userinfo(access_token)
            user, created = sso.provision_user(profile)
            ticket = sso.issue_ticket(user, profile)
            detail = {"sub": profile.get("sub", ""), "email": profile.get("email", "")}
            sso.record_audit(user, "统一身份认证登录", "sso_login", detail, ip)
            if created:
                sso.record_audit(
                    user, "首次开通统一身份认证账号", "sso_bind", detail, ip
                )
        except sso.SsoError as exc:
            sso.record_audit(
                None,
                "统一身份认证登录失败",
                "sso_failed",
                {
                    "reason": str(exc),
                    "state": (params.get("state") or "")[:16],
                },
                ip,
            )
            return _error_redirect(origin, str(exc))

        query = urlencode({"ticket": ticket, "next": state.next_path if state else "/"})
        return HttpResponseRedirect(f"{origin}/sso/callback?{query}")


class SsoExchangeView(APIView):
    """前端用一次性票据换取平台 JWT。"""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def post(self, request):
        ticket = (request.data or {}).get("ticket") or ""
        try:
            user = sso.consume_ticket(ticket)
        except sso.SsoError as exc:
            return Response({"message": str(exc)}, status=400)

        refresh = LoginSerializer.get_token(user)
        return Response(
            {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "user": ProfileSerializer(user).data,
            }
        )
