"""平台默认配置项。种子命令与设置接口共用。"""

DEFAULT_SETTINGS = {
    "execution": {
        "default_timeout": 30,
        "default_retries": 3,
        "parallel_workers": 4,
        "report_retention_days": 90,
    },
    "security": {
        "mask_secrets": True,
        "password_min_length": 8,
        "session_hours": 8,
    },
    "notification": {
        "notify_on_success": False,
        "notify_on_failure": False,
    },
}
