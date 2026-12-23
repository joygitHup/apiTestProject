"""报告归档：压缩 Allure 结果，上传对象存储并生成可在线查看的 HTML 报告。"""
from __future__ import annotations

import logging
import shutil
import subprocess
import zipfile
from pathlib import Path

from django.conf import settings

from apps.reports.models import Report

logger = logging.getLogger(__name__)


def zip_directory(source_dir: Path, target_zip: Path) -> Path:
    target_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target_zip, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in source_dir.rglob("*"):
            if path.is_file():
                archive.write(path, path.relative_to(source_dir))
    return target_zip


def archive_report(run, source_dir: Path) -> Report | None:
    """归档 Allure 结果目录；对象存储不可用时落本地兜底。"""
    if not source_dir.exists() or not any(source_dir.iterdir()):
        return None

    local_dir = settings.REPORT_LOCAL_DIR
    local_dir.mkdir(parents=True, exist_ok=True)
    zip_path = local_dir / f"run_{run.id}_allure.zip"
    zip_directory(source_dir, zip_path)

    key = f"runs/{run.id}/allure-results.zip"
    storage = Report.Storage.S3
    size = zip_path.stat().st_size

    try:
        from apps.reports import storage as object_storage

        size = object_storage.upload_file(zip_path, key, content_type="application/zip")
        zip_path.unlink(missing_ok=True)
    except Exception as exc:  # 对象存储异常时保留本地文件
        logger.warning("报告上传对象存储失败，回退本地存储: %s", exc)
        storage = Report.Storage.LOCAL
        key = str(zip_path)

    report, _ = Report.objects.update_or_create(
        run=run,
        defaults={
            "format": Report.Format.ALLURE,
            "storage": storage,
            "object_key": key,
            "size": size,
        },
    )
    return report


def report_download_url(report: Report, expires: int = 3600) -> str | None:
    if report.storage != Report.Storage.S3:
        return None
    try:
        from apps.reports import storage as object_storage

        return object_storage.presigned_url(report.object_key, expires=expires)
    except Exception as exc:
        logger.warning("生成报告下载链接失败: %s", exc)
        return None


def report_local_file(report: Report) -> Path | None:
    if report.storage == Report.Storage.LOCAL:
        path = Path(report.object_key)
        return path if path.exists() else None
    destination = settings.REPORT_LOCAL_DIR / f"run_{report.run_id}_allure.zip"
    try:
        from apps.reports import storage as object_storage

        object_storage.download_to(report.object_key, destination)
        return destination
    except Exception as exc:
        logger.warning("下载报告失败: %s", exc)
        return None


def allure_html_dir(run_id: int) -> Path:
    """返回某次执行的 Allure HTML 报告目录。"""
    return settings.ALLURE_HTML_DIR / f"run_{run_id}"


def generate_allure_html(run, source_dir: Path) -> Path | None:
    """调用 Allure CLI 将结果目录生成静态 HTML 报告，供在线查看。"""
    target_dir = allure_html_dir(run.id)
    shutil.rmtree(target_dir, ignore_errors=True)
    target_dir.parent.mkdir(parents=True, exist_ok=True)
    executable = shutil.which(settings.ALLURE_BIN) or settings.ALLURE_BIN
    command = [
        executable,
        "generate",
        str(source_dir),
        "-o",
        str(target_dir),
        "--clean",
        "--name",
        f"{run.code} Allure Report",
    ]
    try:
        process = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=300,
        )
        if process.returncode != 0 or not (target_dir / "index.html").exists():
            logger.warning(
                "Allure HTML 报告生成失败（exit=%s）: %s",
                process.returncode,
                (process.stderr or process.stdout or "")[-2000:],
            )
            shutil.rmtree(target_dir, ignore_errors=True)
            return None
        return target_dir
    except (OSError, subprocess.TimeoutExpired) as exc:
        logger.warning("Allure HTML 报告生成异常: %s", exc)
        shutil.rmtree(target_dir, ignore_errors=True)
        return None


def _safe_extract(archive: zipfile.ZipFile, target_dir: Path) -> None:
    """解压报告压缩包，阻止 zip slip 路径穿越。"""
    root = target_dir.resolve()
    for member in archive.infolist():
        destination = (root / member.filename).resolve()
        if not destination.is_relative_to(root):
            raise zipfile.BadZipFile(f"压缩包包含非法路径: {member.filename}")
    archive.extractall(target_dir)


def ensure_allure_html(run) -> Path | None:
    """返回 Allure HTML 目录；历史执行缺少 HTML 时从已归档 ZIP 按需重建。"""
    target_dir = allure_html_dir(run.id)
    if (target_dir / "index.html").exists():
        return target_dir

    report = getattr(run, "report", None)
    if report is None:
        logger.warning("执行 %s 没有归档报告，无法生成 Allure HTML", run.id)
        return None
    zip_path = report_local_file(report)
    if not zip_path or not zip_path.exists():
        logger.warning("执行 %s 的报告压缩包不可用", run.id)
        return None

    extract_dir = settings.ENGINE_WORKSPACE_DIR / f"run_{run.id}_allure_extract"
    shutil.rmtree(extract_dir, ignore_errors=True)
    extract_dir.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(zip_path) as archive:
            _safe_extract(archive, extract_dir)
        return generate_allure_html(run, extract_dir)
    except (zipfile.BadZipFile, OSError) as exc:
        logger.warning("从归档 ZIP 重建 Allure HTML 失败: %s", exc)
        return None
    finally:
        shutil.rmtree(extract_dir, ignore_errors=True)
        if report.storage == Report.Storage.S3:
            zip_path.unlink(missing_ok=True)
