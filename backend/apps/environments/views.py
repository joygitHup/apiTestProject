"""环境与变量接口。"""
import time

import requests
from django.db import transaction
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.permissions import SAFE_METHODS
from rest_framework.response import Response

from apps.common.viewset import BaseModelViewSet
from apps.environments.models import Environment, EnvironmentVariable
from apps.environments.serializers import (
    EnvironmentSerializer,
    EnvironmentVariableSerializer,
)
from apps.environments.services import (
    build_environment_context,
    invalidate_environment_cache,
)


class EnvironmentViewSet(BaseModelViewSet):
    queryset = Environment.objects.select_related("project").prefetch_related("variables")
    serializer_class = EnvironmentSerializer
    capability_namespace = "environment"
    project_field = "project"
    search_fields = ["name", "label", "base_url", "description"]
    filterset_fields = ["project", "is_active", "auth_type"]
    ordering_fields = ["created_at", "updated_at", "name"]

    def get_required_capability(self) -> str:
        if self.action == "reveal":
            return "secret:reveal"
        if self.action in {"variables", "variable_detail", "test_connection", "duplicate"}:
            if self.request.method in SAFE_METHODS:
                return "environment:read"
            return "environment:write"
        return super().get_required_capability()

    def perform_update(self, serializer):
        super().perform_update(serializer)
        invalidate_environment_cache(serializer.instance.id)

    def perform_destroy(self, instance):
        env_id = instance.id
        super().perform_destroy(instance)
        invalidate_environment_cache(env_id)

    @action(detail=True, methods=["post"], url_path="duplicate")
    def duplicate(self, request, pk=None):
        """复制环境及其变量，密钥重新加密写入，不返回明文。"""
        source = self.get_object()
        name = (request.data.get("name") or f"{source.name}-copy").strip()
        if Environment.objects.filter(project=source.project, name=name).exists():
            return Response(
                {"message": "环境标识已存在"}, status=status.HTTP_400_BAD_REQUEST
            )
        with transaction.atomic():
            environment = Environment.objects.create(
                project=source.project,
                name=name,
                label=f"{source.label or source.name} 副本",
                base_url=source.base_url,
                timeout=source.timeout,
                verify_ssl=source.verify_ssl,
                auth_type=source.auth_type,
                default_headers=source.default_headers,
                description=source.description,
                is_active=source.is_active,
            )
            for variable in source.variables.all():
                clone = EnvironmentVariable(
                    environment=environment,
                    key=variable.key,
                    scope=variable.scope,
                    is_secret=variable.is_secret,
                    description=variable.description,
                )
                clone.set_plain_value(variable.get_plain_value())
                clone.save()
        self.log_action(
            action="复制环境",
            action_code="create",
            instance=environment,
            detail={"source_environment_id": source.id},
        )
        return Response(
            EnvironmentSerializer(environment).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["get", "post"], url_path="variables")
    def variables(self, request, pk=None):
        environment = self.get_object()
        if request.method == "GET":
            items = environment.variables.all()
            return Response(EnvironmentVariableSerializer(items, many=True).data)

        serializer = EnvironmentVariableSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        variable = serializer.save(environment=environment)
        invalidate_environment_cache(environment.id)
        self.log_action(
            action="新增环境变量",
            action_code="create",
            target_type="environment_variable",
            target_name=f"{environment.name}.{variable.key}",
            detail={"environment_id": environment.id, "is_secret": variable.is_secret},
        )
        return Response(
            EnvironmentVariableSerializer(variable).data,
            status=status.HTTP_201_CREATED,
        )

    @action(
        detail=True,
        methods=["get", "put", "patch", "delete"],
        url_path=r"variables/(?P<var_id>\d+)",
    )
    def variable_detail(self, request, pk=None, var_id=None):
        environment = self.get_object()
        try:
            variable = environment.variables.get(id=var_id)
        except EnvironmentVariable.DoesNotExist:
            return Response({"message": "变量不存在"}, status=status.HTTP_404_NOT_FOUND)

        if request.method == "GET":
            return Response(EnvironmentVariableSerializer(variable).data)
        if request.method == "DELETE":
            key = variable.key
            variable.delete()
            invalidate_environment_cache(environment.id)
            self.log_action(
                action="删除环境变量",
                action_code="delete",
                target_type="environment_variable",
                target_name=f"{environment.name}.{key}",
                detail={"environment_id": environment.id},
            )
            return Response(status=status.HTTP_204_NO_CONTENT)

        serializer = EnvironmentVariableSerializer(
            variable, data=request.data, partial=request.method == "PATCH"
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        invalidate_environment_cache(environment.id)
        self.log_action(
            action="修改环境变量",
            action_code="update",
            target_type="environment_variable",
            target_name=f"{environment.name}.{variable.key}",
            detail={"environment_id": environment.id},
        )
        return Response(serializer.data)

    @action(
        detail=True,
        methods=["post"],
        url_path=r"variables/(?P<var_id>\d+)/reveal",
    )
    def reveal(self, request, pk=None, var_id=None):
        """查看密钥明文，仅具备 secret:reveal 能力的角色可用。"""
        environment = self.get_object()
        try:
            variable = environment.variables.get(id=var_id)
        except EnvironmentVariable.DoesNotExist:
            return Response({"message": "变量不存在"}, status=status.HTTP_404_NOT_FOUND)
        if not variable.is_secret:
            return Response(
                {"id": variable.id, "key": variable.key, "value": variable.value}
            )
        self.log_action(
            action="查看密钥明文",
            action_code="reveal",
            target_type="environment_variable",
            target_name=f"{environment.name}.{variable.key}",
            detail={"environment_id": environment.id},
        )
        return Response(
            {"id": variable.id, "key": variable.key, "value": variable.get_plain_value()}
        )

    @action(detail=True, methods=["post"], url_path="test-connection")
    def test_connection(self, request, pk=None):
        """使用缓存后的环境上下文探测连通性。"""
        environment = self.get_object()
        context = build_environment_context(environment)
        started = time.perf_counter()
        try:
            response = requests.get(
                context["base_url"],
                timeout=min(context.get("timeout", 10), 10),
                verify=context.get("verify_ssl", True),
            )
            elapsed = int((time.perf_counter() - started) * 1000)
            return Response(
                {
                    "ok": True,
                    "status_code": response.status_code,
                    "elapsed_ms": elapsed,
                }
            )
        except requests.RequestException as exc:
            elapsed = int((time.perf_counter() - started) * 1000)
            return Response(
                {"ok": False, "error": str(exc), "elapsed_ms": elapsed},
                status=status.HTTP_200_OK,
            )
