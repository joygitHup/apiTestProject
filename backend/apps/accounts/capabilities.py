"""RBAC 能力码清单：供角色权限界面展示与权限校验复用。"""

CAPABILITY_GROUPS = [
    {
        "module": "项目",
        "items": [
            {"code": "project:read", "label": "查看项目"},
            {"code": "project:write", "label": "管理项目"},
        ],
    },
    {
        "module": "环境",
        "items": [
            {"code": "environment:read", "label": "查看环境与变量"},
            {"code": "environment:write", "label": "管理环境与变量"},
            {"code": "secret:reveal", "label": "查看密钥明文"},
        ],
    },
    {
        "module": "接口",
        "items": [
            {"code": "api:read", "label": "查看接口、在线调试"},
            {"code": "api:write", "label": "管理接口、导入 Swagger"},
        ],
    },
    {
        "module": "用例",
        "items": [
            {"code": "case:read", "label": "查看用例"},
            {"code": "case:write", "label": "编排用例、单用例执行"},
            {"code": "uielement:read", "label": "查看 UI 元素库"},
            {"code": "uielement:write", "label": "管理 UI 元素库"},
        ],
    },
    {
        "module": "数据",
        "items": [
            {"code": "dataset:read", "label": "查看数据集"},
            {"code": "dataset:write", "label": "管理数据集与数据行"},
        ],
    },
    {
        "module": "套件",
        "items": [
            {"code": "suite:read", "label": "查看测试套件"},
            {"code": "suite:write", "label": "管理套件与定时配置"},
        ],
    },
    {
        "module": "执行与报告",
        "items": [
            {"code": "run:read", "label": "查看执行记录与报告"},
            {"code": "run:execute", "label": "触发、取消、重跑执行"},
            {"code": "report:read", "label": "查看、导出与对比报告"},
        ],
    },
    {
        "module": "通知",
        "items": [
            {"code": "notification:read", "label": "查看通知渠道"},
            {"code": "notification:write", "label": "配置通知渠道"},
        ],
    },
    {
        "module": "成员",
        "items": [
            {"code": "user:read", "label": "查看平台成员"},
            {"code": "user:write", "label": "管理成员、重置密码"},
        ],
    },
    {
        "module": "角色",
        "items": [
            {"code": "role:read", "label": "查看角色"},
            {"code": "role:write", "label": "配置角色权限"},
        ],
    },
    {
        "module": "平台配置",
        "items": [
            {"code": "setting:read", "label": "查看平台配置"},
            {"code": "setting:manage", "label": "修改配置、查看 CI 令牌"},
        ],
    },
    {
        "module": "审计",
        "items": [{"code": "audit:read", "label": "查看审计日志"}],
    },
]

WILDCARD = "*"

ALL_CAPABILITIES = {
    item["code"] for group in CAPABILITY_GROUPS for item in group["items"]
}

# 资源命名空间，用于校验 `资源:*` 形式的通配能力码
CAPABILITY_NAMESPACES = {code.split(":", 1)[0] for code in ALL_CAPABILITIES}


def is_wildcard_code(code: str) -> bool:
    """`资源:*` 通配是否合法：资源名需为已知命名空间。"""
    if not code.endswith(":*"):
        return False
    return code[:-2] in CAPABILITY_NAMESPACES


def validate_permissions(permissions) -> list[str]:
    """校验能力码合法性；支持 * 与 资源:* 通配；未知能力码将导致整批拒绝。"""
    if not isinstance(permissions, list):
        raise ValueError("权限需为能力码数组")
    result: list[str] = []
    invalid: list[str] = []
    for item in permissions:
        code = str(item).strip()
        if not code:
            continue
        if code == WILDCARD or code in ALL_CAPABILITIES or is_wildcard_code(code):
            result.append(code)
        else:
            invalid.append(code)
    if invalid:
        raise ValueError(f"未知权限码: {', '.join(invalid)}")
    return result
