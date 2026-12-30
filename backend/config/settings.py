"""Django 配置：管理服务（DRF）+ 执行引擎（pytest/allure）+ 任务队列（Celery）。"""
import os
import sys
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")

log_dir = BASE_DIR / "var"
log_dir.mkdir(parents=True, exist_ok=True)


def env_bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "dev-insecure-change-me")
DEBUG = env_bool("DJANGO_DEBUG", True)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "*") or ["*"]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "django_filters",
    "corsheaders",
    "drf_spectacular",
    "apps.common",
    "apps.accounts",
    "apps.projects",
    "apps.environments",
    "apps.apis",
    "apps.datasets",
    "apps.testcases",
    "apps.uiauto",
    "apps.suites",
    "apps.executions",
    "apps.reports",
    "apps.notifications",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# 复用现有 Docker PostgreSQL 实例，仅新建库
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("DB_NAME", "apitest_platform"),
        "USER": os.getenv("DB_USER", "postgres"),
        "PASSWORD": os.getenv("DB_PASSWORD", "123456"),
        "HOST": os.getenv("DB_HOST", "127.0.0.1"),
        "PORT": os.getenv("DB_PORT", "5434"),
        "CONN_MAX_AGE": 60,
        "OPTIONS": {"connect_timeout": 5},
    }
}

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "zh-hans"
TIME_ZONE = "Asia/Shanghai"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# 通知邮件：本地走控制台，生产替换为 SMTP
EMAIL_BACKEND = os.getenv(
    "EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend"
)
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "apitest@example.com")
EMAIL_HOST = os.getenv("EMAIL_HOST", "")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "25"))
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", False)
EMAIL_USE_SSL = env_bool("EMAIL_USE_SSL", False)
EMAIL_TIMEOUT = int(os.getenv("EMAIL_TIMEOUT", "15"))


# ---------------------------------------------------------------------------
# Redis：环境配置缓存 / 任务状态 / 分布式锁
# ---------------------------------------------------------------------------
REDIS_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
ENV_CACHE_TTL = int(os.getenv("ENV_CACHE_TTL", "300"))

# 缓存与任务状态分库：db3 存放仪表盘/环境变量缓存，避免多 worker 各存一份导致失效不同步
CACHE_REDIS_URL = os.getenv("CACHE_REDIS_URL", "redis://127.0.0.1:6379/3")

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": CACHE_REDIS_URL,
        "KEY_PREFIX": "apitest",
    }
}

# ---------------------------------------------------------------------------
# REST framework
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "DEFAULT_PAGINATION_CLASS": "apps.common.pagination.StandardPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_FILTER_BACKENDS": (
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ),
    "EXCEPTION_HANDLER": "apps.common.exceptions.api_exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(hours=8),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    # 刷新即轮换并拉黑旧 refresh，配合登出/改密实现令牌撤销
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
}

# 登录防爆破：连续失败达到阈值后锁定账号+IP 组合
LOGIN_MAX_FAILURES = int(os.getenv("LOGIN_MAX_FAILURES", "5"))
LOGIN_LOCK_SECONDS = int(os.getenv("LOGIN_LOCK_SECONDS", "300"))

# ---------------------------------------------------------------------------
# 统一身份认证：OIDC 授权码 + PKCE（client_secret 仅保存在后端）
# ---------------------------------------------------------------------------
SSO_ENABLED = env_bool("SSO_ENABLED", False)
SSO_PROVIDER_NAME = os.getenv("SSO_PROVIDER_NAME", "统一身份认证")
SSO_ISSUER = os.getenv("SSO_ISSUER", "")
SSO_DISCOVERY_URL = os.getenv("SSO_DISCOVERY_URL", "")
# 发现文档不可用时回退到显式端点配置
SSO_AUTHORIZATION_ENDPOINT = os.getenv("SSO_AUTHORIZATION_ENDPOINT", "")
SSO_TOKEN_ENDPOINT = os.getenv("SSO_TOKEN_ENDPOINT", "")
SSO_USERINFO_ENDPOINT = os.getenv("SSO_USERINFO_ENDPOINT", "")
SSO_JWKS_URI = os.getenv("SSO_JWKS_URI", "")
SSO_CLIENT_ID = os.getenv("SSO_CLIENT_ID", "")
SSO_CLIENT_SECRET = os.getenv("SSO_CLIENT_SECRET", "")
SSO_SCOPE = os.getenv("SSO_SCOPE", "openid profile email")
# client_secret_basic 或 client_secret_post
SSO_TOKEN_AUTH_METHOD = os.getenv("SSO_TOKEN_AUTH_METHOD", "client_secret_basic")
# 必须与 IdP 侧登记的 redirect_uri 完全一致
SSO_REDIRECT_URI = os.getenv("SSO_REDIRECT_URI", "")
# 登录完成后回跳的前端地址；允许来自 SSO_ALLOWED_ORIGINS 的其他来源
SSO_FRONTEND_BASE_URL = os.getenv("SSO_FRONTEND_BASE_URL", "http://127.0.0.1:3000")
SSO_ALLOWED_ORIGINS = env_list(
    "SSO_ALLOWED_ORIGINS",
    "http://127.0.0.1:3000,http://localhost:3000",
)
SSO_DEFAULT_ROLE = os.getenv("SSO_DEFAULT_ROLE", "viewer")
SSO_AUTO_CREATE_USER = env_bool("SSO_AUTO_CREATE_USER", True)
# 开启后登录页只保留统一身份认证入口
SSO_FORCE_SSO = env_bool("SSO_FORCE_SSO", False)
SSO_LOGOUT_URL = os.getenv("SSO_LOGOUT_URL", "")
SSO_HTTP_TIMEOUT = int(os.getenv("SSO_HTTP_TIMEOUT", "10"))
# 授权会话（state/PKCE verifier）与一次性登录票据的有效期
SSO_STATE_TTL = int(os.getenv("SSO_STATE_TTL", "600"))
SSO_TICKET_TTL = int(os.getenv("SSO_TICKET_TTL", "120"))

# 接口文档开关（生产可关闭 /api/docs 与 /api/schema）
ENABLE_API_DOCS = env_bool("ENABLE_API_DOCS", True)

# 仪表盘聚合缓存秒数
DASHBOARD_CACHE_TTL = int(os.getenv("DASHBOARD_CACHE_TTL", "60"))

# 审计日志保留天数（定时任务按此清理）
AUDIT_LOG_RETENTION_DAYS = int(os.getenv("AUDIT_LOG_RETENTION_DAYS", "180"))

SPECTACULAR_SETTINGS = {
    "TITLE": "TestHub 接口与 UI 自动化测试平台 API",
    "DESCRIPTION": "项目/环境/接口/用例/数据集/套件/执行/报告/通知 管理接口",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

# ---------------------------------------------------------------------------
# CORS：Vue3 + Element Plus 前端联调
# ---------------------------------------------------------------------------
CORS_ALLOW_ALL_ORIGINS = DEBUG
CORS_ALLOWED_ORIGINS = env_list(
    "CORS_ALLOWED_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000",
)
CORS_ALLOW_CREDENTIALS = True

# ---------------------------------------------------------------------------
# 敏感配置加密：应用层 AES-256-GCM（可切换 KMS Provider）
# ---------------------------------------------------------------------------
SECRET_PROVIDER = os.getenv("SECRET_PROVIDER", "aes")
APP_ENCRYPTION_KEY = os.getenv("APP_ENCRYPTION_KEY", "")

# ---------------------------------------------------------------------------
# Celery：起步 Redis + Celery，后续可平滑替换为 MQ
# ---------------------------------------------------------------------------
CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://127.0.0.1:6379/1")
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "redis://127.0.0.1:6379/2")
CELERY_TASK_ALWAYS_EAGER = env_bool("CELERY_TASK_ALWAYS_EAGER", False)
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_TRACK_STARTED = True
CELERY_BEAT_SCHEDULE = {
    "dispatch-scheduled-suites": {
        "task": "apps.executions.tasks.dispatch_scheduled_suites",
        "schedule": 60.0,
    },
    "cleanup-expired-runs": {
        "task": "apps.executions.tasks.cleanup_expired_runs",
        "schedule": 3600.0,
    },
    "cleanup-audit-logs": {
        "task": "apps.common.tasks.cleanup_audit_logs",
        "schedule": 86400.0,
    },
    "cleanup-ui-artifacts": {
        "task": "apps.executions.tasks.cleanup_ui_artifacts",
        "schedule": 86400.0,
    },
    "cleanup-ui-sessions": {
        "task": "apps.executions.tasks.cleanup_ui_sessions",
        "schedule": 86400.0,
    },
    "check-ui-element-health": {
        "task": "apps.uiauto.tasks.check_element_health",
        "schedule": 21600.0,
    },
}

# ---------------------------------------------------------------------------
# 报告对象存储（MinIO / S3 兼容）
# ---------------------------------------------------------------------------
REPORT_STORAGE_BACKEND = os.getenv("REPORT_STORAGE_BACKEND", "s3")
MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "http://127.0.0.1:9000")
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", "")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", "")
MINIO_BUCKET = os.getenv("MINIO_BUCKET", "apitest-reports")
MINIO_REGION = os.getenv("MINIO_REGION", "us-east-1")
REPORT_RETENTION_DAYS = int(os.getenv("REPORT_RETENTION_DAYS", "90"))
REPORT_LOCAL_DIR = Path(os.getenv("REPORT_LOCAL_DIR", BASE_DIR / "var" / "reports"))
ALLURE_BIN = os.getenv("ALLURE_BIN", "allure")
ALLURE_HTML_DIR = Path(os.getenv("ALLURE_HTML_DIR", BASE_DIR / "var" / "allure-html"))
ALLURE_TICKET_MAX_AGE = int(os.getenv("ALLURE_TICKET_MAX_AGE", "7200"))

# ---------------------------------------------------------------------------
# 执行引擎：pytest / requests / allure / pytest-xdist
# ---------------------------------------------------------------------------
ENGINE_PYTHON = os.getenv("ENGINE_PYTHON", sys.executable)
ENGINE_MAX_WORKERS = int(os.getenv("ENGINE_MAX_WORKERS", "4"))
ENGINE_TIMEOUT = int(os.getenv("ENGINE_TIMEOUT", "1800"))
ENGINE_WORKSPACE_DIR = Path(os.getenv("ENGINE_WORKSPACE_DIR", BASE_DIR / "var" / "workspaces"))

# ---------------------------------------------------------------------------
# UI 自动化（Playwright）：默认三浏览器矩阵
# ---------------------------------------------------------------------------
UI_BROWSERS = env_list("UI_BROWSERS", "chromium,firefox,webkit")
UI_HEADLESS = env_bool("UI_HEADLESS", True)
UI_STEP_TIMEOUT = int(os.getenv("UI_STEP_TIMEOUT", "10000"))
UI_NAVIGATION_TIMEOUT = int(os.getenv("UI_NAVIGATION_TIMEOUT", "30000"))
UI_TRACE = env_bool("UI_TRACE", True)
UI_VIDEO = env_bool("UI_VIDEO", False)
# 浏览器实例资源开销远高于接口用例，UI 用例并发单独限流
UI_MAX_WORKERS = int(os.getenv("UI_MAX_WORKERS", "2"))
# UI 失败产物（截图/trace/录屏）本地落盘目录，供平台内直接预览
UI_ARTIFACT_DIR = Path(os.getenv("UI_ARTIFACT_DIR", BASE_DIR / "var" / "ui-artifacts"))
# 登录态复用：auto=读会话目录下的 session_state.json，留空则不复用，也可填绝对路径
UI_STORAGE_STATE = os.getenv("UI_STORAGE_STATE", "auto")
# 登录态（storage_state）存放根目录，执行时按项目分目录下发
UI_SESSION_DIR = Path(os.getenv("UI_SESSION_DIR", BASE_DIR / "var" / "ui-sessions"))
# 登录态文件保留天数：会话文件含账号凭据，过期即清理
UI_SESSION_RETENTION_DAYS = int(os.getenv("UI_SESSION_RETENTION_DAYS", "7"))
# UI 用例失败后自动重跑次数，仅在重跑通过时标记为 flaky，不计入失败
UI_FLAKY_RETRY = int(os.getenv("UI_FLAKY_RETRY", "1"))
# UI 产物保留天数，成功用例的产物执行结束即清理
UI_ARTIFACT_RETENTION_DAYS = int(os.getenv("UI_ARTIFACT_RETENTION_DAYS", "14"))
# UI 用例独立队列，避免浏览器任务挤占接口用例的 worker
UI_QUEUE = os.getenv("UI_QUEUE", "ui")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "standard"},
        "file": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": str(log_dir / "backend.log"),
            "maxBytes": 10 * 1024 * 1024,
            "backupCount": 3,
            "formatter": "standard",
            "encoding": "utf-8",
        },
    },
    "root": {"handlers": ["console", "file"], "level": os.getenv("LOG_LEVEL", "INFO")},
}
