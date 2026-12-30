"""初始化平台角色、管理员账号与默认配置。"""
import os

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import Role, User
from apps.common.models import SystemSetting
from apps.common.settings_defaults import DEFAULT_SETTINGS

ROLES = [
    {
        "code": "admin",
        "name": "管理员",
        "description": "平台全量权限，可管理用户、角色与系统配置",
        "permissions": ["*"],
    },
    {
        "code": "test_dev",
        "name": "测试开发",
        "description": "可管理项目内全部测试资产并执行任务",
        "permissions": [
            "project:*",
            "environment:*",
            "api:*",
            "case:*",
            "uielement:*",
            "dataset:*",
            "suite:*",
            "run:*",
            "report:*",
            "notification:*",
            "user:read",
            "role:read",
            "setting:read",
            "setting:manage",
            "audit:read",
            "secret:reveal",
        ],
    },
    {
        "code": "test_engineer",
        "name": "测试工程师",
        "description": "可编辑用例与数据、执行任务，不可查看密钥明文",
        "permissions": [
            "project:read",
            "environment:read",
            "api:read",
            "case:read",
            "case:write",
            "uielement:read",
            "uielement:write",
            "dataset:read",
            "dataset:write",
            "suite:read",
            "run:read",
            "run:execute",
            "report:read",
            "notification:read",
            "setting:read",
        ],
    },
    {
        "code": "viewer",
        "name": "只读",
        "description": "仅可查看测试资产与执行结果",
        "permissions": [
            "project:read",
            "environment:read",
            "api:read",
            "case:read",
            "uielement:read",
            "dataset:read",
            "suite:read",
            "run:read",
            "report:read",
            "notification:read",
            "setting:read",
        ],
    },
]


class Command(BaseCommand):
    help = "初始化角色、管理员账号与平台默认配置"

    @transaction.atomic
    def handle(self, *args, **options):
        for item in ROLES:
            role, created = Role.objects.update_or_create(
                code=item["code"],
                defaults={
                    "name": item["name"],
                    "description": item["description"],
                    "permissions": item["permissions"],
                    "is_system": True,
                },
            )
            action = "创建" if created else "更新"
            self.stdout.write(f"{action}角色: {role.code} ({role.name})")

        admin_role = Role.objects.get(code="admin")
        username = os.getenv("ADMIN_USERNAME", "admin")
        password = os.getenv("ADMIN_PASSWORD", "Admin@123456")
        email = os.getenv("ADMIN_EMAIL", "admin@example.com")
        user, created = User.objects.get_or_create(
            username=username,
            defaults={
                "name": "平台管理员",
                "email": email,
                "role": admin_role,
                "is_staff": True,
                "is_superuser": True,
            },
        )
        if created:
            user.set_password(password)
            user.save()
            self.stdout.write(f"创建管理员账号: {username} / {password}")
        else:
            changed = False
            if user.role_id != admin_role.id:
                user.role = admin_role
                changed = True
            if not user.is_superuser:
                user.is_superuser = True
                user.is_staff = True
                changed = True
            if changed:
                user.save()
                self.stdout.write(f"修正管理员账号: {username}")

        for key, value in DEFAULT_SETTINGS.items():
            SystemSetting.objects.update_or_create(
                key=key,
                defaults={"value": value, "description": f"{key} 默认配置"},
            )
        self.stdout.write(self.style.SUCCESS("平台初始化完成"))
