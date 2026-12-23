"""数据集文件解析：JSON / CSV / YAML / Excel。"""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path

import yaml


def _normalize(rows: list) -> list[dict]:
    normalized: list[dict] = []
    for row in rows:
        if isinstance(row, dict):
            normalized.append({str(key): value for key, value in row.items()})
        else:
            normalized.append({"value": row})
    return normalized


def parse_rows(filename: str, content: bytes) -> list[dict]:
    suffix = Path(filename or "").suffix.lower()
    if suffix == ".json":
        payload = json.loads(content.decode("utf-8-sig"))
        if isinstance(payload, dict):
            payload = payload.get("rows") or payload.get("data") or [payload]
        if not isinstance(payload, list):
            raise ValueError("JSON 数据需为数组或包含 rows 字段")
        return _normalize(payload)

    if suffix in {".yaml", ".yml"}:
        payload = yaml.safe_load(content.decode("utf-8-sig"))
        if isinstance(payload, dict):
            payload = payload.get("rows") or payload.get("data") or [payload]
        if not isinstance(payload, list):
            raise ValueError("YAML 数据需为数组或包含 rows 字段")
        return _normalize(payload)

    if suffix == ".csv":
        text = content.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        return _normalize(list(reader))

    if suffix in {".xlsx", ".xlsm"}:
        from openpyxl import load_workbook

        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        sheet = workbook.active
        rows = list(sheet.iter_rows(values_only=True))
        if not rows:
            return []
        headers = [str(item) if item is not None else f"col{i}" for i, item in enumerate(rows[0])]
        result = []
        for row in rows[1:]:
            result.append(
                {
                    headers[index]: row[index] if index < len(row) else None
                    for index in range(len(headers))
                }
            )
        workbook.close()
        return _normalize(result)

    raise ValueError("仅支持 .json / .csv / .yaml / .yml / .xlsx 文件")
