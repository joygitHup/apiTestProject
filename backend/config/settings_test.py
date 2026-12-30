"""测试专用配置：独立测试库 + 任务同步执行 + 内存邮件。

运行方式（backend 目录）：
    python manage.py test tests --settings=config.settings_test

测试库默认 `apitest_platform_test`，可用环境变量 TEST_DB_NAME 覆盖；
Django 测试运行器会自动创建并在结束后销毁，不会影响开发库数据。
"""
import os

from config.settings import *  # noqa: F401,F403

DEBUG = False

# 独立测试库：与开发库 apitest_platform 物理分离
DATABASES["default"]["TEST"] = {
    "NAME": os.getenv("TEST_DB_NAME", "apitest_platform_test"),
}

# 任务在测试进程内同步执行，避免依赖 Celery Worker
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = False
CELERY_BROKER_URL = os.getenv("TEST_CELERY_BROKER_URL", "redis://127.0.0.1:6379/14")
CELERY_RESULT_BACKEND = os.getenv("TEST_CELERY_RESULT_BACKEND", "redis://127.0.0.1:6379/14")

# 任务状态使用独立 Redis DB，避免与开发数据互相干扰
REDIS_URL = os.getenv("TEST_REDIS_URL", "redis://127.0.0.1:6379/15")

# 测试断言依赖进程内缓存（可直接读取缓存键），因此不使用 Redis
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "apitest-test",
    }
}

# 邮件走内存后端，断言 outbox 即可，不会真实发送
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

# 报告与执行工作区落到独立目录，避免污染开发数据
REPORT_LOCAL_DIR = BASE_DIR / "var" / "test" / "reports"  # noqa: F405
ALLURE_HTML_DIR = BASE_DIR / "var" / "test" / "allure-html"  # noqa: F405
ENGINE_WORKSPACE_DIR = BASE_DIR / "var" / "test" / "workspaces"  # noqa: F405

# 加速测试：使用轻量密码哈希
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# 加速测试：UI 执行用例只跑 chromium，且关闭 flaky 重跑（测试应确定性失败）
UI_BROWSERS = ["chromium"]
UI_FLAKY_RETRY = 0

# 登录防护回到默认阈值：不受开发 .env 中放宽的配置影响，锁定场景可被断言
LOGIN_MAX_FAILURES = 5
LOGIN_LOCK_SECONDS = 300

# 统一身份认证默认关闭，相关用例按需 override_settings 指向本地 Stub IdP
SSO_ENABLED = False
