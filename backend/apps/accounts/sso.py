"""统一身份认证（OIDC 授权码 + PKCE）服务层。

凭据只保存在后端：前端仅拿到授权地址与一次性票据，client_secret 不出网。
流程：
    1. /auth/sso/authorize/ 生成 state + PKCE verifier + nonce，返回授权地址；
    2. IdP 回调 /auth/sso/callback/ 校验 state，用 code 换 token，取 userinfo，
       校验 id_token 签名后开通/更新本地账号；
    3. 回调 302 到前端 /sso/callback 并携带一次性票据，前端用票据换取平台 JWT。
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import secrets
from dataclasses import dataclass
from urllib.parse import urlencode

import jwt
import requests
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from jwt.algorithms import RSAAlgorithm

from apps.accounts.models import Role, User
from apps.common.models import AuditLog

logger = logging.getLogger(__name__)

PROVIDER_KEY = "oidc"
STATE_KEY = "sso:state:{state}"
TICKET_KEY = "sso:ticket:{ticket}"
METADATA_KEY = "sso:metadata"
JWKS_KEY = "sso:jwks"

# userinfo.status 出现这些取值时视为已停用
DISABLED_STATUS = {"disabled", "inactive", "locked", "suspended", "离职", "停用"}


class SsoError(Exception):
    """统一身份认证过程中的可展示错误。"""


@dataclass
class SsoState:
    """一次授权会话的临时数据。"""

    code_verifier: str
    nonce: str
    origin: str
    next_path: str


# ---------------------------------------------------------------------------
# 配置与元数据
# ---------------------------------------------------------------------------
def enabled() -> bool:
    return bool(getattr(settings, "SSO_ENABLED", False))


def _require_config() -> None:
    if not enabled():
        raise SsoError("统一身份认证未启用")
    if not settings.SSO_CLIENT_ID or not settings.SSO_REDIRECT_URI:
        raise SsoError("统一身份认证参数不完整，请检查 SSO_CLIENT_ID / SSO_REDIRECT_URI")


def provider_metadata() -> dict:
    """读取 IdP 元数据（优先发现文档，失败回退到显式端点配置）。"""
    cached = cache.get(METADATA_KEY)
    if cached:
        return cached

    fallback = {
        "issuer": settings.SSO_ISSUER,
        "authorization_endpoint": settings.SSO_AUTHORIZATION_ENDPOINT,
        "token_endpoint": settings.SSO_TOKEN_ENDPOINT,
        "userinfo_endpoint": settings.SSO_USERINFO_ENDPOINT,
        "jwks_uri": settings.SSO_JWKS_URI,
        "end_session_endpoint": settings.SSO_LOGOUT_URL,
    }
    discovery_url = settings.SSO_DISCOVERY_URL
    if not discovery_url:
        return fallback
    try:
        response = requests.get(discovery_url, timeout=settings.SSO_HTTP_TIMEOUT)
        response.raise_for_status()
        metadata = response.json()
    except (requests.RequestException, ValueError) as exc:
        logger.warning("读取 IdP 发现文档失败，回退到本地端点配置：%s", exc)
        return fallback

    result = {**fallback, **{k: v for k, v in metadata.items() if v}}
    cache.set(METADATA_KEY, result, 600)
    return result


def _endpoint(name: str) -> str:
    value = provider_metadata().get(name)
    if not value:
        raise SsoError("统一身份认证端点未配置，请检查 SSO_DISCOVERY_URL")
    return value


def _allowed_origins() -> list[str]:
    origins = [item.rstrip("/") for item in settings.SSO_ALLOWED_ORIGINS if item]
    base = (settings.SSO_FRONTEND_BASE_URL or "").rstrip("/")
    if base and base not in origins:
        origins.append(base)
    return origins


def resolve_origin(origin: str | None) -> str:
    """回跳来源白名单校验：登录态存在浏览器 localStorage，必须回到同一 origin。"""
    candidate = (origin or "").rstrip("/")
    if candidate and candidate in _allowed_origins():
        return candidate
    return (settings.SSO_FRONTEND_BASE_URL or "").rstrip("/")


def _safe_next(next_path: str | None) -> str:
    path = (next_path or "").strip()
    if not path.startswith("/") or path.startswith("//") or "\\" in path:
        return "/"
    return path


# ---------------------------------------------------------------------------
# 授权会话
# ---------------------------------------------------------------------------
def _pkce_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def build_authorize_url(origin: str | None, next_path: str | None) -> str:
    """生成授权地址，并把 state/verifier/nonce 暂存到缓存。"""
    _require_config()
    state = secrets.token_urlsafe(24)
    verifier = secrets.token_urlsafe(48)
    nonce = secrets.token_urlsafe(24)
    payload = SsoState(
        code_verifier=verifier,
        nonce=nonce,
        origin=resolve_origin(origin),
        next_path=_safe_next(next_path),
    )
    cache.set(STATE_KEY.format(state=state), payload.__dict__, settings.SSO_STATE_TTL)

    params = {
        "response_type": "code",
        "client_id": settings.SSO_CLIENT_ID,
        "redirect_uri": settings.SSO_REDIRECT_URI,
        "scope": settings.SSO_SCOPE,
        "state": state,
        "nonce": nonce,
        "code_challenge": _pkce_challenge(verifier),
        "code_challenge_method": "S256",
    }
    return f"{_endpoint('authorization_endpoint')}?{urlencode(params)}"


def consume_state(state: str) -> SsoState:
    """取出并删除授权会话，state 一次性使用。"""
    key = STATE_KEY.format(state=state or "")
    payload = cache.get(key)
    cache.delete(key)
    if not payload:
        raise SsoError("登录会话已过期，请重新发起统一身份认证登录")
    return SsoState(**payload)


# ---------------------------------------------------------------------------
# 令牌与用户信息
# ---------------------------------------------------------------------------
def exchange_code(code: str, state: SsoState) -> dict:
    """授权码换 token（client_secret_basic / client_secret_post）。"""
    data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": settings.SSO_REDIRECT_URI,
        "code_verifier": state.code_verifier,
    }
    auth = None
    if settings.SSO_TOKEN_AUTH_METHOD == "client_secret_post":
        data["client_id"] = settings.SSO_CLIENT_ID
        data["client_secret"] = settings.SSO_CLIENT_SECRET
    else:
        auth = (settings.SSO_CLIENT_ID, settings.SSO_CLIENT_SECRET)

    try:
        response = requests.post(
            _endpoint("token_endpoint"),
            data=data,
            auth=auth,
            timeout=settings.SSO_HTTP_TIMEOUT,
        )
    except requests.RequestException as exc:
        raise SsoError(f"无法连接统一身份认证服务：{exc}") from exc
    if response.status_code >= 400:
        logger.warning("换取 token 失败：%s %s", response.status_code, response.text[:500])
        raise SsoError("授权码校验失败，可能是回调地址与 IdP 登记值不一致或授权码已过期")
    try:
        return response.json()
    except ValueError as exc:
        raise SsoError("统一身份认证返回的 token 格式不正确") from exc


def _get_jwks() -> dict:
    cached = cache.get(JWKS_KEY)
    if cached:
        return cached
    try:
        response = requests.get(_endpoint("jwks_uri"), timeout=settings.SSO_HTTP_TIMEOUT)
        response.raise_for_status()
        jwks = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise SsoError(f"获取 IdP 公钥失败：{exc}") from exc
    cache.set(JWKS_KEY, jwks, 600)
    return jwks


def verify_id_token(id_token: str, state: SsoState) -> dict:
    """按 kid 取公钥校验 id_token（RS256），并核对 nonce。"""
    try:
        header = jwt.get_unverified_header(id_token)
    except jwt.PyJWTError as exc:
        raise SsoError("id_token 格式不正确") from exc

    kid = header.get("kid")
    keys = _get_jwks().get("keys", [])
    jwk = next((item for item in keys if not kid or item.get("kid") == kid), None)
    if not jwk:
        raise SsoError("IdP 未提供匹配的签名公钥")
    public_key = RSAAlgorithm.from_jwk(json.dumps(jwk))

    options = {"verify_aud": True}
    issuer = settings.SSO_ISSUER or provider_metadata().get("issuer")
    try:
        claims = jwt.decode(
            id_token,
            public_key,
            algorithms=["RS256"],
            audience=settings.SSO_CLIENT_ID,
            issuer=issuer or None,
            options=options,
        )
    except jwt.PyJWTError as exc:
        raise SsoError(f"id_token 校验失败：{exc}") from exc

    if state.nonce and claims.get("nonce") not in (None, state.nonce):
        raise SsoError("id_token 的 nonce 与本次登录不匹配")
    return claims


def fetch_userinfo(access_token: str) -> dict:
    try:
        response = requests.get(
            _endpoint("userinfo_endpoint"),
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=settings.SSO_HTTP_TIMEOUT,
        )
    except requests.RequestException as exc:
        raise SsoError(f"无法获取用户信息：{exc}") from exc
    if response.status_code >= 400:
        raise SsoError("获取统一身份认证用户信息失败")
    try:
        return response.json()
    except ValueError as exc:
        raise SsoError("统一身份认证返回的用户信息格式不正确") from exc


# ---------------------------------------------------------------------------
# 账号开通
# ---------------------------------------------------------------------------
def _default_role() -> Role | None:
    return Role.objects.filter(code=settings.SSO_DEFAULT_ROLE).first()


def provision_user(profile: dict) -> tuple[User, bool]:
    """按 sub 匹配账号，未匹配则自动开通（默认只读角色），返回 (用户, 是否新建)。"""
    sub = str(profile.get("sub") or "").strip()
    if not sub:
        raise SsoError("统一身份认证未返回用户唯一标识 sub")

    status = str(profile.get("status") or "").strip().lower()
    if status in DISABLED_STATUS:
        raise SsoError("该账号在统一身份认证中已停用，请联系管理员")

    name = str(profile.get("name") or profile.get("preferred_username") or "").strip()
    email = str(profile.get("email") or "").strip()

    user = User.objects.filter(
        external_provider=PROVIDER_KEY, external_id=sub
    ).first()
    created = False
    if user is None:
        if not settings.SSO_AUTO_CREATE_USER:
            raise SsoError("该工号尚未开通平台账号，请联系管理员")
        if User.objects.filter(username=sub).exists():
            raise SsoError(
                "本地已存在同工号账号且未绑定统一身份认证，请联系管理员处理后再登录"
            )
        with transaction.atomic():
            user = User.objects.create(
                username=sub,
                name=name or sub,
                email=email,
                role=_default_role(),
                external_provider=PROVIDER_KEY,
                external_id=sub,
                sso_bound_at=timezone.now(),
            )
            user.set_unusable_password()
            user.save(update_fields=["password"])
        created = True

    if not user.is_active:
        raise SsoError("该账号已在平台停用，请联系管理员")

    changed = []
    if name and user.name != name:
        user.name = name
        changed.append("name")
    if email and user.email != email:
        user.email = email
        changed.append("email")
    if user.sso_bound_at is None:
        user.sso_bound_at = timezone.now()
        changed.append("sso_bound_at")
    user.last_active_at = timezone.now()
    changed.append("last_active_at")
    if changed:
        user.save(update_fields=changed)
    return user, created


def record_audit(
    user: User | None, action: str, action_code: str, detail: dict, ip: str = ""
) -> None:
    """认证类审计：SSO 流程不经过 ViewSet，直接落库。"""
    try:
        AuditLog.objects.create(
            user=user,
            username=(user.username if user else detail.get("sub", ""))[:64],
            action=action,
            action_code=action_code,
            target_type="user" if user else "",
            target_id=str(user.pk) if user else "",
            target_name=(user.display_name if user else detail.get("sub", ""))[:255],
            detail=detail,
            ip=ip or None,
        )
    except Exception:  # 审计失败不影响登录
        logger.exception("写入统一身份认证审计日志失败")


# ---------------------------------------------------------------------------
# 一次性登录票据：前端凭票据换取平台 JWT
# ---------------------------------------------------------------------------
def issue_ticket(user: User, profile: dict) -> str:
    ticket = secrets.token_urlsafe(32)
    cache.set(
        TICKET_KEY.format(ticket=ticket),
        {"user_id": user.pk, "sub": profile.get("sub", "")},
        settings.SSO_TICKET_TTL,
    )
    return ticket


def consume_ticket(ticket: str) -> User:
    key = TICKET_KEY.format(ticket=ticket or "")
    payload = cache.get(key)
    cache.delete(key)
    if not payload:
        raise SsoError("登录票据已失效，请重新登录")
    user = User.objects.filter(pk=payload["user_id"]).first()
    if user is None or not user.is_active:
        raise SsoError("账号不存在或已停用")
    return user
