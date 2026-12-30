"""路由汇总。"""
from django.conf import settings
from django.contrib import admin
from django.urls import include, path

from apps.apis.views import MockDispatcherView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/auth/", include("apps.accounts.urls")),
    path("api/v1/", include("apps.common.urls")),
    path("api/v1/", include("apps.projects.urls")),
    path("api/v1/", include("apps.environments.urls")),
    path("api/v1/", include("apps.apis.urls")),
    path("api/v1/", include("apps.datasets.urls")),
    path("api/v1/", include("apps.testcases.urls")),
    path("api/v1/", include("apps.uiauto.urls")),
    path("api/v1/", include("apps.suites.urls")),
    path("api/v1/", include("apps.executions.urls")),
    path("api/v1/", include("apps.notifications.urls")),
    # 公共 Mock 路由：不依赖登录态，按 Mock 规则返回模拟响应
    path("api/mock/<path:path>", MockDispatcherView.as_view(), name="mock-dispatch"),
]

# 接口文档按配置开放，生产环境可通过 ENABLE_API_DOCS=false 关闭
if settings.ENABLE_API_DOCS:
    from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

    urlpatterns += [
        path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
        path(
            "api/docs/",
            SpectacularSwaggerView.as_view(url_name="schema"),
            name="swagger-ui",
        ),
    ]
