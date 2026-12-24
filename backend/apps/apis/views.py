"""接口管理接口，含 Swagger 批量导入与 Mock 规则。"""
import json
import re
import time
from urllib.parse import urljoin, urlparse

import requests
import yaml
from django.db.models import Count
from django.http import HttpResponse, JsonResponse
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.apis.models import ApiDefinition, MockRule
from apps.apis.serializers import ApiDefinitionSerializer, MockRuleSerializer
from apps.common.viewset import BaseModelViewSet
from apps.projects.models import Project, ProjectMember

HTTP_METHODS = {"get", "post", "put", "patch", "delete", "head", "options"}

# 路径推断模块时跳过的通用前缀段（apis 常为真实资源，不列入）
GROUP_PATH_NOISE = {
    "api",
    "rest",
    "internal",
    "public",
    "external",
    "default",
    "docs",
    "swagger",
    "openapi",
}
# 标签无实际归类含义时忽略
GROUP_TAG_NOISE = {"api", "apis", "rest", "default", "默认分组", "untagged", "others"}


def _meaningful_group_name(value: str) -> bool:
    text = str(value or "").strip()
    if not text or text.lower() in GROUP_TAG_NOISE:
        return False
    return not re.fullmatch(r"v\d+", text.lower())


def _group_from_path(path: str) -> str:
    """从路径推断模块名，如 /api/v1/users/{id}/ → users。"""
    for segment in str(path or "").split("/"):
        segment = segment.strip()
        if not segment or "{" in segment:
            continue
        if segment.lower() in GROUP_PATH_NOISE or re.fullmatch(r"v\d+", segment.lower()):
            continue
        return segment[:64]
    return ""


def _derive_group(path: str, tags, group_by: str = "auto") -> str:
    """按归类策略推导模块名称。

    - auto：Swagger 标签优先，标签缺失或无意义时按路径首段兜底
    - tag：仅用标签
    - path：仅用路径
    - none：全部归入默认分组
    """
    mode = str(group_by or "auto").lower()
    if mode == "none":
        return "默认分组"
    tag = ""
    for item in tags or []:
        if _meaningful_group_name(item):
            tag = str(item).strip()[:64]
            break
    if mode == "tag":
        return tag or "默认分组"
    if mode == "path":
        return _group_from_path(path) or "默认分组"
    return tag or _group_from_path(path) or "默认分组"


class ApiDefinitionViewSet(BaseModelViewSet):
    queryset = ApiDefinition.objects.select_related("project")
    serializer_class = ApiDefinitionSerializer
    capability_namespace = "api"
    project_field = "project"
    search_fields = ["name", "path", "group", "description"]
    filterset_fields = ["project", "method", "group", "status"]
    ordering_fields = ["created_at", "updated_at", "name"]

    @action(detail=False, methods=["get"], url_path="groups")
    def groups(self, request):
        """接口分组及数量统计，供列表左侧分组导航使用。"""
        queryset = self.get_queryset()
        project_id = request.query_params.get("project")
        if project_id:
            queryset = queryset.filter(project_id=project_id)
        rows = (
            queryset.values("group")
            .annotate(count=Count("id"))
            .order_by("group")
        )
        return Response(
            [
                {"name": row["group"] or "默认分组", "count": row["count"]}
                for row in rows
            ]
        )

    @action(detail=False, methods=["post"], url_path="import-swagger")
    def import_swagger(self, request):
        """导入 Swagger/OpenAPI 2.0、3.0 文档，支持 JSON、YAML 或在线文档地址。"""
        payload = request.data or {}
        project_id = payload.get("project") or request.query_params.get("project")
        spec = payload.get("spec")
        url = str(payload.get("url") or "").strip()
        if not project_id:
            return Response({"message": "缺少项目ID"}, status=status.HTTP_400_BAD_REQUEST)
        if spec is None and url:
            try:
                spec = _fetch_openapi_spec(url)
            except Exception as exc:  # 网络、解析错误统一提示
                return Response(
                    {"message": f"在线获取 OpenAPI 文档失败：{exc}"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        if not isinstance(spec, dict) or not isinstance(spec.get("paths"), dict):
            return Response(
                {"message": "无效的 Swagger 文档：缺少 paths"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            project = Project.objects.get(id=project_id)
        except Project.DoesNotExist:
            return Response({"message": "项目不存在"}, status=status.HTTP_404_NOT_FOUND)

        if not request.user.is_platform_admin and not ProjectMember.objects.filter(
            project=project, user=request.user
        ).exists():
            return Response({"message": "无权操作该项目"}, status=status.HTTP_403_FORBIDDEN)

        prepared = []
        group_by = str(payload.get("group_by") or "auto").lower()
        for path, operations in spec["paths"].items():
            if not isinstance(operations, dict):
                continue
            for method, operation in operations.items():
                if method.lower() not in HTTP_METHODS:
                    continue
                operation = operation or {}
                tags = operation.get("tags") or []
                name = (
                    operation.get("summary")
                    or operation.get("operationId")
                    or f"{method.upper()} {path}"
                )
                prepared.append(
                    {
                        "method": method.upper(),
                        "path": path,
                        "name": name[:128],
                        "group": _derive_group(path, tags, group_by),
                        "tags": tags,
                        "description": (operation.get("description") or "")[:255],
                        "body_template": _extract_body_example(operation),
                    }
                )

        # 预演模式：只返回差异，不落库
        if payload.get("dry_run"):
            created_count = updated_count = unchanged = 0
            changes = []
            for item in prepared:
                existing = ApiDefinition.objects.filter(
                    project=project, method=item["method"], path=item["path"]
                ).first()
                if existing is None:
                    created_count += 1
                    action_name = "create"
                    diff = {}
                else:
                    diff = {
                        field: {"before": getattr(existing, field), "after": item[field]}
                        for field in ("name", "group", "description", "tags", "body_template")
                        if getattr(existing, field) != item[field]
                    }
                    if diff:
                        updated_count += 1
                        action_name = "update"
                    else:
                        unchanged += 1
                        action_name = "unchanged"
                changes.append({**item, "action": action_name, "diff": diff})
            return Response(
                {
                    "dry_run": True,
                    "project": project.id,
                    "group_by": group_by,
                    "total": len(prepared),
                    "created": created_count,
                    "updated": updated_count,
                    "unchanged": unchanged,
                    "changes": changes[:200],
                }
            )

        created_count = 0
        updated_count = 0
        errors = []
        for item in prepared:
            try:
                _, created = ApiDefinition.objects.update_or_create(
                    project=project,
                    method=item["method"],
                    path=item["path"],
                    defaults={
                        "name": item["name"],
                        "group": item["group"],
                        "tags": item["tags"],
                        "description": item["description"],
                        "body_template": item["body_template"],
                        "source": ApiDefinition.Source.SWAGGER,
                    },
                )
            except Exception as exc:  # 单条失败不影响整体导入
                errors.append(
                    {"path": item["path"], "method": item["method"], "error": str(exc)}
                )
                continue
            if created:
                created_count += 1
            else:
                updated_count += 1

        self.log_action(
            action="导入 Swagger 接口",
            action_code="import",
            target_type="api_definition",
            target_name=project.name,
            detail={"created": created_count, "updated": updated_count, "errors": len(errors)},
        )
        return Response(
            {
                "created": created_count,
                "updated": updated_count,
                "errors": errors,
                "project": project.id,
            }
        )

    @action(detail=False, methods=["post"], url_path="reclassify")
    def reclassify(self, request):
        """按归类策略重新计算已有接口的模块名称，用于修正历史导入数据。"""
        payload = request.data or {}
        project_id = payload.get("project") or request.query_params.get("project")
        if not project_id:
            return Response({"message": "缺少项目ID"}, status=status.HTTP_400_BAD_REQUEST)
        try:
            project = Project.objects.get(id=project_id)
        except Project.DoesNotExist:
            return Response({"message": "项目不存在"}, status=status.HTTP_404_NOT_FOUND)
        if not request.user.is_platform_admin and not ProjectMember.objects.filter(
            project=project, user=request.user
        ).exists():
            return Response({"message": "无权操作该项目"}, status=status.HTTP_403_FORBIDDEN)

        group_by = str(payload.get("group_by") or "auto").lower()
        updated = 0
        samples = []
        queryset = ApiDefinition.objects.filter(project=project).only(
            "id", "name", "path", "group", "tags"
        )
        for api in queryset.iterator():
            target = _derive_group(api.path, api.tags, group_by)
            if target == api.group:
                continue
            if len(samples) < 20:
                samples.append(
                    {
                        "id": api.id,
                        "name": api.name,
                        "path": api.path,
                        "before": api.group,
                        "after": target,
                    }
                )
            api.group = target
            api.save(update_fields=["group", "updated_at"])
            updated += 1

        self.log_action(
            action="重新归类接口模块",
            action_code="update",
            target_type="api_definition",
            target_name=project.name,
            detail={"updated": updated, "group_by": group_by},
        )
        return Response(
            {
                "project": project.id,
                "group_by": group_by,
                "updated": updated,
                "samples": samples,
            }
        )

    @action(detail=True, methods=["post"], url_path="debug")
    def debug(self, request, pk=None):
        """在线调试：按环境上下文真实发送一次请求，返回状态码、耗时与响应内容。"""
        api = self.get_object()
        payload = request.data or {}
        environment = None
        env_id = payload.get("environment") or payload.get("environment_id")
        if env_id:
            from apps.environments.models import Environment

            environment = Environment.objects.filter(
                id=env_id, project=api.project
            ).first()
            if environment is None:
                return Response(
                    {"message": "环境不存在或不属于当前项目"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        try:
            result = _send_debug_request(api, payload, environment)
        except ValueError as exc:
            return Response({"message": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(result)


class MockRuleViewSet(BaseModelViewSet):
    """项目级 Mock 规则维护。"""

    queryset = MockRule.objects.select_related("project")
    serializer_class = MockRuleSerializer
    capability_namespace = "api"
    project_field = "project"
    search_fields = ["name", "path", "description"]
    filterset_fields = ["project", "method", "match_type", "enabled"]
    ordering_fields = ["created_at", "updated_at", "priority", "name"]


class MockDispatcherView(APIView):
    """公共 Mock 路由：按规则返回模拟响应，供被测系统替换未就绪依赖。"""

    permission_classes = [AllowAny]
    authentication_classes = []

    def _dispatch(self, request, path: str):
        method = request.method.upper()
        target = "/" + (path or "").lstrip("/")
        queryset = MockRule.objects.filter(enabled=True, method=method)
        project_code = (
            request.query_params.get("_project")
            or request.headers.get("X-Project-Code")
            or ""
        ).strip()
        if project_code:
            queryset = queryset.filter(project__code=project_code)
        for rule in queryset.order_by("-priority", "id"):
            if not rule.matches(method, target):
                continue
            if rule.delay_ms:
                time.sleep(min(rule.delay_ms / 1000.0, 30))
            body = rule.body if rule.body is not None else {}
            response = JsonResponse(body, status=rule.status_code, safe=False)
            for key, value in (rule.headers or {}).items():
                response[str(key)] = str(value)
            response["X-Mock-Rule"] = str(rule.id)
            return response
        return JsonResponse(
            {"message": "未匹配到 Mock 规则", "path": target},
            status=404,
        )

    def get(self, request, path=""):
        return self._dispatch(request, path)

    def post(self, request, path=""):
        return self._dispatch(request, path)

    def put(self, request, path=""):
        return self._dispatch(request, path)

    def patch(self, request, path=""):
        return self._dispatch(request, path)

    def delete(self, request, path=""):
        return self._dispatch(request, path)


def _send_debug_request(api, payload: dict, environment) -> dict:
    """构建并发送调试请求；参数/请求体支持 {{变量}} 占位符。"""
    from apps.environments.services import build_environment_context
    from engine.runtime import _resolve_auth, render

    context = build_environment_context(environment) if environment else {}
    variables = context.get("variables") or {}
    base_url = str(payload.get("base_url") or context.get("base_url") or "").rstrip("/")
    path = str(payload.get("path") or api.path or "").strip()
    method = str(payload.get("method") or api.method).upper()
    if not path:
        raise ValueError("缺少请求路径")

    try:
        if path.startswith(("http://", "https://")):
            url = render(path, variables)
        elif base_url:
            url = urljoin(base_url + "/", render(path, variables).lstrip("/"))
        else:
            raise ValueError("请选择执行环境，或填写 Base URL 后再调试")
        headers = render(
            {
                **(context.get("headers") or {}),
                **(api.headers or {}),
                **(payload.get("headers") or {}),
            },
            variables,
        )
        params = render(
            {**(api.query_params or {}), **(payload.get("params") or {})}, variables
        )
        body = payload.get("body")
        if body in (None, "", {}):
            body = api.body_template or None
        if method in {"GET", "HEAD"}:
            json_body = None
            raw_data = None
        elif isinstance(body, (dict, list)):
            json_body = render(body, variables)
            raw_data = None
        else:
            json_body = None
            raw_data = render(str(body), variables) if body else None
    except AssertionError as exc:  # render 遇到未定义变量
        raise ValueError(str(exc)) from exc

    timeout = min(float(payload.get("timeout") or context.get("timeout") or 30), 120)
    auth = _resolve_auth(context.get("auth") or {}, headers, variables)
    request_echo = {
        "method": method,
        "url": url,
        "headers": headers,
        "params": params or {},
        "body": json_body if json_body is not None else raw_data,
    }

    started = time.perf_counter()
    try:
        response = requests.request(
            method,
            url,
            headers=headers,
            params=params or None,
            json=json_body,
            data=raw_data,
            timeout=timeout,
            verify=bool(context.get("verify_ssl", True)),
            auth=auth,
        )
    except requests.RequestException as exc:
        return {
            "ok": False,
            "error": str(exc),
            "elapsed_ms": int((time.perf_counter() - started) * 1000),
            "request": request_echo,
        }

    elapsed = int((time.perf_counter() - started) * 1000)
    text = response.text or ""
    try:
        response_json = response.json()
    except ValueError:
        response_json = None
    return {
        "ok": 200 <= response.status_code < 400,
        "status_code": response.status_code,
        "elapsed_ms": elapsed,
        "size": len(response.content or b""),
        "url": response.url,
        "headers": dict(response.headers),
        "body": text[:50000],
        "json": response_json,
        "request": request_echo,
    }


def _extract_body_example(operation: dict) -> dict:
    """从 Swagger 2.0 / OpenAPI 3.x 中提取请求体示例。"""
    parameters = operation.get("parameters") or []
    for parameter in parameters:
        if parameter.get("in") == "body":
            schema = parameter.get("schema") or {}
            return schema.get("example") or schema.get("default") or {}
    request_body = operation.get("requestBody") or {}
    content = request_body.get("content") or {}
    for media in content.values():
        schema = media.get("schema") or {}
        if schema.get("example"):
            return schema["example"]
    return {}


def _parse_openapi_text(text: str) -> dict | None:
    """解析 JSON 或 YAML 格式的 OpenAPI 文档。"""
    text = (text or "").strip()
    if not text:
        return None
    try:
        data = json.loads(text)
        if isinstance(data, dict) and isinstance(data.get("paths"), dict):
            return data
    except json.JSONDecodeError:
        pass
    try:
        data = yaml.safe_load(text)
        if isinstance(data, dict) and isinstance(data.get("paths"), dict):
            return data
    except yaml.YAMLError:
        pass
    return None


def _download(url: str, timeout: int = 15) -> requests.Response:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("仅支持 http/https 地址")
    response = requests.get(
        url,
        timeout=timeout,
        headers={
            "Accept": "application/json, application/yaml, text/yaml, text/html, */*",
            "User-Agent": "APITest-Swagger-Importer/1.0",
        },
    )
    response.raise_for_status()
    return response


def _fetch_openapi_spec(url: str) -> dict:
    """从在线地址获取 OpenAPI 文档；若为 Swagger UI 页面则自动解析 schema 地址。"""
    target = url.split("#", 1)[0].strip()
    response = _download(target)
    spec = _parse_openapi_text(response.text)
    if spec:
        return spec

    html = response.text
    match = re.search(r"""url\s*:\s*["']([^"']+)["']""", html) or re.search(
        r'"url"\s*:\s*"([^"]+)"', html
    )
    if not match:
        raise ValueError("未找到 OpenAPI 规范，请提供 JSON/YAML 地址")
    schema_url = urljoin(response.url, match.group(1))
    schema_response = _download(schema_url)
    spec = _parse_openapi_text(schema_response.text)
    if not spec:
        raise ValueError(f"规范地址 {schema_url} 返回内容不是有效的 OpenAPI 文档")
    return spec
