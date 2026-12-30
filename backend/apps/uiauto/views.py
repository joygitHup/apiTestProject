"""UI 元素库接口。"""
import django_filters
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.common.viewset import BaseModelViewSet
from apps.uiauto.models import UiElement
from apps.uiauto.schema import validate_locators
from apps.uiauto.serializers import UiElementSerializer, locator_type_choices
from engine.ui_runtime import BROWSERS


class UiElementFilter(django_filters.FilterSet):
    """元素筛选：page 与分页参数同名，页面筛选改用 page_name。"""

    page_name = django_filters.CharFilter(field_name="page", lookup_expr="icontains")

    class Meta:
        model = UiElement
        fields = ["project", "name", "health_status"]


class UiElementViewSet(BaseModelViewSet):
    queryset = UiElement.objects.select_related("project")
    serializer_class = UiElementSerializer
    capability_namespace = "uielement"
    project_field = "project"
    search_fields = ["name", "page", "description"]
    filterset_class = UiElementFilter
    ordering_fields = ["created_at", "updated_at", "name", "page"]
    action_capabilities = {
        "locator_types": "uielement:read",
        "probe": "uielement:read",
        "usages": "uielement:read",
        "health_check": "uielement:write",
    }

    @action(detail=True, methods=["get"], url_path="usages")
    def usages(self, request, pk=None):
        """元素被用例引用的位置，用于删除前影响面确认。"""
        from apps.uiauto.services import find_element_usages

        element = self.get_object()
        items = find_element_usages(element)
        return Response({"count": len(items), "items": items})

    @action(detail=True, methods=["post"], url_path="health-check")
    def health_check(self, request, pk=None):
        """元素巡检：在真实浏览器验证候选定位器，写回健康状态。"""
        from apps.uiauto.services import probe_element_health

        element = self.get_object()
        payload = request.data or {}
        url = str(
            payload.get("url")
            or element.health_url
            or (element.health_detail or {}).get("url")
            or ""
        ).strip()
        if not url:
            return Response(
                {"message": "请提供元素所在页面地址 url"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not url.lower().startswith(("http://", "https://")):
            return Response(
                {"message": "url 仅支持 http/https 协议"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        browser = str(payload.get("browser") or "chromium").lower()
        if browser not in BROWSERS:
            return Response(
                {"message": f"浏览器仅支持 {list(BROWSERS)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not element.locators:
            return Response(
                {"message": "元素未配置定位器，无法巡检"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            result = probe_element_health(
                element,
                url,
                browser=browser,
                timeout=int(payload.get("timeout") or 3000),
            )
        except AssertionError as exc:
            return Response({"message": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as exc:  # noqa: BLE001 - 浏览器异常统一转为可读错误
            return Response(
                {"message": f"巡检执行失败: {exc}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        # 记住本次巡检地址，定时巡检与下次巡检直接复用
        if element.health_url != url:
            element.health_url = url
            element.save(update_fields=["health_url", "updated_at"])
        self.log_action(
            "UI 元素巡检",
            "uielement_health_check",
            instance=element,
            detail={"url": url, "browser": browser, "healthy": result["healthy"]},
        )
        return Response(
            {
                "healthy": result["healthy"],
                "detail": result["detail"],
                "element": UiElementSerializer(element).data,
            }
        )

    def destroy(self, request, *args, **kwargs):
        """删除保护：仍被用例引用的元素不允许删除。"""
        from apps.uiauto.services import find_element_usages

        element = self.get_object()
        usages = find_element_usages(element)
        if usages:
            return Response(
                {
                    "message": f"元素已被 {len(usages)} 处用例步骤引用，请先解除引用后再删除",
                    "usages": usages[:20],
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        return super().destroy(request, *args, **kwargs)

    @action(detail=False, methods=["get"], url_path="locator-types")
    def locator_types(self, request):
        """支持的定位器类型清单。"""
        return Response(locator_type_choices())

    @action(detail=False, methods=["post"], url_path="probe")
    def probe(self, request):
        """试定位：在真实浏览器中逐个验证候选定位器，保存元素前实时校验。"""
        payload = request.data or {}
        url = str(payload.get("url") or "").strip()
        if not url:
            return Response(
                {"message": "请提供待验证的页面地址 url"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not url.lower().startswith(("http://", "https://")):
            return Response(
                {"message": "url 仅支持 http/https 协议"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        browser = str(payload.get("browser") or "chromium").lower()
        if browser not in BROWSERS:
            return Response(
                {"message": f"浏览器仅支持 {list(BROWSERS)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        raw_locators = payload.get("locators")
        element_id = payload.get("element_id")
        if not raw_locators and element_id:
            element = self.get_queryset().filter(id=element_id).first()
            if element is None:
                return Response(
                    {"message": "元素不存在或无权访问"},
                    status=status.HTTP_404_NOT_FOUND,
                )
            raw_locators = element.locators
        try:
            locators = validate_locators(raw_locators)
        except ValueError as exc:
            return Response(
                {"message": str(exc)}, status=status.HTTP_400_BAD_REQUEST
            )
        if not locators:
            return Response(
                {"message": "请至少配置一个定位器"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            from engine.ui_runtime import probe_locators

            result = probe_locators(
                url,
                locators,
                browser=browser,
                timeout=int(payload.get("timeout") or 3000),
            )
        except AssertionError as exc:
            return Response(
                {"message": str(exc)}, status=status.HTTP_400_BAD_REQUEST
            )
        except Exception as exc:  # noqa: BLE001 - 浏览器异常统一转为可读错误
            return Response(
                {"message": f"试定位执行失败: {exc}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        matched = sum(1 for item in result.get("results") or [] if item.get("matched"))
        self.log_action(
            "UI 元素试定位",
            "uielement_probe",
            target_name=str(payload.get("element_id") or ""),
            detail={"url": url, "browser": browser, "matched": matched},
        )
        return Response(result)
