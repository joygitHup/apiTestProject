"""数据集接口，支持多格式导入、预览与导出。"""
import csv
import io
import json

from django.db import transaction
from django.db.models import Count
from django.http import HttpResponse
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.common.pagination import StandardPagination
from apps.common.viewset import BaseModelViewSet
from apps.datasets.models import DataSet, DataSetRow
from apps.datasets.parsers import parse_rows
from apps.datasets.serializers import DataSetRowSerializer, DataSetSerializer

MAX_ROWS = 5000
IMPORT_MODES = {"replace", "append", "merge"}


class DataSetViewSet(BaseModelViewSet):
    queryset = DataSet.objects.select_related("project")
    serializer_class = DataSetSerializer
    capability_namespace = "dataset"
    project_field = "project"
    search_fields = ["name", "description"]
    filterset_fields = ["project", "source"]
    ordering_fields = ["created_at", "updated_at", "name"]

    def get_queryset(self):
        return (
            DataSet.objects.select_related("project")
            .annotate(bound_cases=Count("testcases", distinct=True))
            .order_by("-updated_at")
        )

    def get_required_capability(self) -> str | None:
        # 行的增删改属于写操作，查询行仍按读权限
        if self.action in {"rows", "row_detail"} and self.request.method != "GET":
            return "dataset:write"
        return super().get_required_capability()

    @action(detail=True, methods=["get", "post"], url_path="rows")
    def rows(self, request, pk=None):
        """GET 返回数据行（可选 page 分页）；POST 在末尾追加一行。"""
        dataset = self.get_object()
        if request.method == "GET":
            queryset = dataset.rows.all()
            if request.query_params.get("page"):
                paginator = StandardPagination()
                page = paginator.paginate_queryset(queryset, request, view=self)
                return paginator.get_paginated_response(
                    DataSetRowSerializer(page, many=True).data
                )
            return Response(
                DataSetRowSerializer(queryset[:MAX_ROWS], many=True).data
            )

        data = _row_payload(request.data)
        if data is None:
            return Response(
                {"message": "请提供行数据对象"}, status=status.HTTP_400_BAD_REQUEST
            )
        if dataset.rows_count >= MAX_ROWS:
            return Response(
                {"message": f"单个数据集最多 {MAX_ROWS} 行"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        with transaction.atomic():
            row = DataSetRow.objects.create(
                dataset=dataset,
                row_index=dataset.rows.count(),
                data=data,
            )
            _sync_dataset_meta(dataset)
        self.log_action(
            action="新增数据行",
            action_code="create",
            target_type="dataset_row",
            target_name=f"{dataset.name}#{row.row_index}",
            detail={"dataset_id": dataset.id},
        )
        return Response(
            DataSetRowSerializer(row).data, status=status.HTTP_201_CREATED
        )

    @action(detail=True, methods=["patch", "delete"], url_path=r"rows/(?P<row_id>\d+)")
    def row_detail(self, request, pk=None, row_id=None):
        """按行 ID 修改（字段合并）或删除数据行。"""
        dataset = self.get_object()
        row = dataset.rows.filter(id=row_id).first()
        if row is None:
            return Response({"message": "数据行不存在"}, status=status.HTTP_404_NOT_FOUND)

        if request.method == "DELETE":
            with transaction.atomic():
                row.delete()
                _reindex_rows(dataset)
                _sync_dataset_meta(dataset)
            self.log_action(
                action="删除数据行",
                action_code="delete",
                target_type="dataset_row",
                target_name=f"{dataset.name}#{row.row_index}",
                detail={"dataset_id": dataset.id},
            )
            return Response(status=status.HTTP_204_NO_CONTENT)

        data = _row_payload(request.data)
        if data is None:
            return Response(
                {"message": "请提供行数据对象"}, status=status.HTTP_400_BAD_REQUEST
            )
        with transaction.atomic():
            row.data = {**(row.data or {}), **data}
            row.save(update_fields=["data"])
            _sync_dataset_meta(dataset)
        self.log_action(
            action="修改数据行",
            action_code="update",
            target_type="dataset_row",
            target_name=f"{dataset.name}#{row.row_index}",
            detail={"dataset_id": dataset.id, "fields": sorted(data.keys())},
        )
        return Response(DataSetRowSerializer(row).data)

    @action(detail=True, methods=["get"], url_path="preview")
    def preview(self, request, pk=None):
        dataset = self.get_object()
        limit = min(int(request.query_params.get("limit", 50)), 200)
        rows = dataset.rows.all()[:limit]
        return Response(
            {
                "columns": dataset.columns,
                "rows": [
                    {"id": row.id, "row_index": row.row_index, "data": row.data}
                    for row in rows
                ],
                "total": dataset.rows_count,
            }
        )

    @action(detail=True, methods=["get"], url_path="export")
    def export(self, request, pk=None):
        """导出数据集为 CSV / JSON / XLSX 附件。"""
        dataset = self.get_object()
        rows = [row.data for row in dataset.rows.all()[:MAX_ROWS]]
        export_format = (request.query_params.get("fmt") or "csv").lower()
        if export_format == "json":
            content = json.dumps(rows, ensure_ascii=False, indent=2)
            return HttpResponse(
                content,
                content_type="application/json; charset=utf-8",
                headers={
                    "Content-Disposition": f'attachment; filename="dataset-{dataset.id}.json"'
                },
            )

        columns = list(dataset.columns or [])
        for row in rows:
            for key in row.keys():
                if key not in columns:
                    columns.append(key)

        if export_format == "xlsx":
            from openpyxl import Workbook

            workbook = Workbook()
            sheet = workbook.active
            sheet.title = "data"
            sheet.append(columns)
            for row in rows:
                sheet.append([row.get(column, "") for column in columns])
            buffer = io.BytesIO()
            workbook.save(buffer)
            return HttpResponse(
                buffer.getvalue(),
                content_type=(
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                ),
                headers={
                    "Content-Disposition": f'attachment; filename="dataset-{dataset.id}.xlsx"'
                },
            )

        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(columns)
        for row in rows:
            writer.writerow([row.get(column, "") for column in columns])
        return HttpResponse(
            buffer.getvalue().encode("utf-8-sig"),
            content_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="dataset-{dataset.id}.csv"'
            },
        )

    @action(detail=True, methods=["post"], url_path="import")
    def import_rows(self, request, pk=None):
        """导入数据行：mode=replace 覆盖 / append 追加 / merge 按 key 合并。"""
        dataset = self.get_object()
        rows = None
        uploaded = request.FILES.get("file")
        if uploaded:
            try:
                rows = parse_rows(uploaded.name, uploaded.read())
            except (ValueError, UnicodeDecodeError) as exc:
                return Response({"message": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        else:
            payload = request.data.get("rows", request.data)
            if isinstance(payload, dict):
                payload = payload.get("rows")
            if not isinstance(payload, list):
                return Response(
                    {"message": "请提供 rows 数组或上传数据文件"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            rows = [
                {str(key): value for key, value in row.items()}
                if isinstance(row, dict)
                else {"value": row}
                for row in payload
            ]

        mode = str(
            request.data.get("mode") or request.query_params.get("mode") or "replace"
        ).lower()
        if mode not in IMPORT_MODES:
            return Response(
                {"message": f"导入模式需为 {sorted(IMPORT_MODES)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if len(rows) > MAX_ROWS:
            return Response(
                {"message": f"单次最多导入 {MAX_ROWS} 行"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        columns: list[str] = []
        for row in rows:
            for key in row.keys():
                if key not in columns:
                    columns.append(key)

        existing_count = dataset.rows.count()
        if mode in {"append", "merge"} and existing_count + len(rows) > MAX_ROWS:
            return Response(
                {"message": f"单个数据集最多 {MAX_ROWS} 行"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        merge_key = str(
            request.data.get("key") or request.query_params.get("key") or ""
        ).strip()
        if mode == "merge" and not merge_key:
            return Response(
                {"message": "merge 模式需通过 key 指定用于匹配的字段"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            if mode == "replace":
                dataset.rows.all().delete()
                # 覆盖导入时列定义随新数据重建
                dataset.columns = []
                DataSetRow.objects.bulk_create(
                    [
                        DataSetRow(dataset=dataset, row_index=index, data=row)
                        for index, row in enumerate(rows)
                    ]
                )
            elif mode == "append":
                DataSetRow.objects.bulk_create(
                    [
                        DataSetRow(
                            dataset=dataset,
                            row_index=existing_count + index,
                            data=row,
                        )
                        for index, row in enumerate(rows)
                    ]
                )
            else:
                index_map = {
                    str((row.data or {}).get(merge_key)): row
                    for row in dataset.rows.all()
                    if (row.data or {}).get(merge_key) is not None
                }
                next_index = existing_count
                for row in rows:
                    value = row.get(merge_key)
                    matched = index_map.get(str(value)) if value is not None else None
                    if matched is not None:
                        matched.data = {**(matched.data or {}), **row}
                        matched.save(update_fields=["data"])
                        continue
                    created = DataSetRow.objects.create(
                        dataset=dataset, row_index=next_index, data=row
                    )
                    next_index += 1
                    if value is not None:
                        index_map[str(value)] = created
            _sync_dataset_meta(dataset)

        self.log_action(
            action="导入数据集",
            action_code="import",
            instance=dataset,
            detail={"mode": mode, "rows": len(rows), "columns": len(columns)},
        )
        payload = DataSetSerializer(dataset).data
        payload["import_mode"] = mode
        payload["imported"] = len(rows)
        return Response(payload)


def _row_payload(payload) -> dict | None:
    """提取行数据对象，兼容 {"data": {...}} 与直接传字段两种写法。"""
    if hasattr(payload, "dict"):
        payload = payload.dict()
    if not isinstance(payload, dict):
        return None
    inner = payload.get("data")
    if isinstance(inner, dict):
        return {str(key): value for key, value in inner.items()}
    return {str(key): value for key, value in payload.items() if key != "data"}


def _reindex_rows(dataset) -> None:
    """删除行后按顺序重排行号，升序更新可避免唯一约束冲突。"""
    for index, row in enumerate(dataset.rows.order_by("row_index")):
        if row.row_index != index:
            row.row_index = index
            row.save(update_fields=["row_index"])


def _sync_dataset_meta(dataset) -> None:
    """同步行数、列定义与版本号。"""
    columns = list(dataset.columns or [])
    rows_count = 0
    for row in dataset.rows.all():
        rows_count += 1
        for key in (row.data or {}):
            if key not in columns:
                columns.append(key)
    dataset.columns = columns
    dataset.columns_count = len(columns)
    dataset.rows_count = rows_count
    dataset.version += 1
    dataset.save(
        update_fields=[
            "columns",
            "rows_count",
            "columns_count",
            "version",
            "updated_at",
        ]
    )
