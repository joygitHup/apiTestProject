"""统一分页结构。"""
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response


class StandardPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 200

    def paginate_queryset(self, queryset, request, view=None):
        """页码超界时回退到最后一页，避免删除末页数据后列表请求 404。"""
        page_number = request.query_params.get(self.page_query_param, 1)
        paginator = self.django_paginator_class(queryset, self.get_page_size(request))
        try:
            page = int(page_number)
        except (TypeError, ValueError):
            page = 1
        if paginator.num_pages and page > paginator.num_pages:
            request.query_params._mutable = True
            request.query_params[self.page_query_param] = paginator.num_pages
            request.query_params._mutable = False
        return super().paginate_queryset(queryset, request, view=view)

    def get_paginated_response(self, data):
        return Response(
            {
                "count": self.page.paginator.count,
                "page": self.page.number,
                "page_size": self.get_page_size(self.request),
                "total_pages": self.page.paginator.num_pages,
                "results": data,
            }
        )
