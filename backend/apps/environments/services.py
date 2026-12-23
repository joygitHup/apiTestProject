"""环境配置缓存与执行上下文构建。"""
from __future__ import annotations

from django.conf import settings

from apps.common.redis_store import cache_delete, cache_get_json, cache_set_json

CACHE_KEY = "env:config:{env_id}"

BEARER_KEYS = ("AUTH_TOKEN", "TOKEN", "ACCESS_TOKEN")
BASIC_USER_KEYS = ("AUTH_USERNAME", "USERNAME")
BASIC_PASSWORD_KEYS = ("AUTH_PASSWORD", "PASSWORD")
API_KEY_KEYS = ("API_KEY", "X_API_KEY")


def invalidate_environment_cache(env_id: int) -> None:
    cache_delete(CACHE_KEY.format(env_id=env_id))


def _first(variables: dict[str, str], keys: tuple[str, ...]) -> str:
    for key in keys:
        if variables.get(key):
            return variables[key]
    return ""


def build_environment_context(environment) -> dict:
    """构建执行上下文：优先读 Redis 缓存，失效后回源数据库并解密变量。"""
    cache_key = CACHE_KEY.format(env_id=environment.id)
    cached = cache_get_json(cache_key)
    if cached:
        return cached

    variables: dict[str, str] = {}
    for variable in environment.variables.all():
        variables[variable.key] = variable.get_plain_value()

    auth: dict = {"type": environment.auth_type}
    if environment.auth_type == environment.AuthType.BEARER:
        auth["token"] = _first(variables, BEARER_KEYS)
    elif environment.auth_type == environment.AuthType.BASIC:
        auth["username"] = _first(variables, BASIC_USER_KEYS)
        auth["password"] = _first(variables, BASIC_PASSWORD_KEYS)
    elif environment.auth_type == environment.AuthType.API_KEY:
        auth["api_key"] = _first(variables, API_KEY_KEYS)
        auth["header"] = variables.get("API_KEY_HEADER", "X-API-Key")
    elif environment.auth_type == environment.AuthType.OAUTH2:
        # 优先使用环境变量中的静态令牌；未配置时由执行引擎用 client_credentials 换取
        auth["token"] = _first(variables, BEARER_KEYS)
        auth["token_url"] = variables.get("OAUTH2_TOKEN_URL", "")
        auth["client_id"] = variables.get("OAUTH2_CLIENT_ID", "")
        auth["client_secret"] = variables.get("OAUTH2_CLIENT_SECRET", "")
        auth["scope"] = variables.get("OAUTH2_SCOPE", "")

    context = {
        "base_url": environment.base_url,
        "timeout": environment.timeout,
        "verify_ssl": environment.verify_ssl,
        "headers": environment.default_headers or {},
        "auth": auth,
        "variables": variables,
    }
    # Redis 为内部受信缓存，TTL 短；数据库仍只保存 AES 密文
    cache_set_json(cache_key, context, ttl=settings.ENV_CACHE_TTL)
    return context
