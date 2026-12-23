"""执行记录创建与入队。"""
from __future__ import annotations

from django.utils import timezone

from apps.executions.models import CaseResult, TestRun
from apps.executions.status import update_run_status
from apps.suites.models import SuiteCase

DEFAULT_OPTIONS = {
    "is_parallel": True,
    "max_parallel": 2,
    "stop_on_failure": False,
    "rerun_failures": 0,
}


def _build_options(suite=None, overrides: dict | None = None) -> dict:
    options = dict(DEFAULT_OPTIONS)
    if suite is not None:
        options.update(
            {
                "is_parallel": suite.is_parallel,
                "max_parallel": suite.max_parallel,
                "stop_on_failure": suite.stop_on_failure,
                "rerun_failures": suite.rerun_failures,
            }
        )
    if overrides:
        options.update({key: value for key, value in overrides.items() if value is not None})
    return options


def create_run(
    *,
    project,
    environment,
    cases: list,
    suite=None,
    user=None,
    trigger: str = TestRun.Trigger.MANUAL,
    name: str = "",
    options: dict | None = None,
) -> TestRun:
    """创建执行记录，并预生成待执行用例结果，便于前端展示进度。"""
    if options is None:
        options = _build_options(suite)
    run = TestRun.objects.create(
        project=project,
        suite=suite,
        environment=environment,
        name=name or (suite.name if suite else "单用例执行"),
        trigger=trigger,
        triggered_by=user,
        options=options,
        total=len(cases),
    )
    CaseResult.objects.bulk_create(
        [
            CaseResult(
                run=run,
                case=case,
                case_name=case.name,
                module=case.module,
                status=CaseResult.Status.PENDING,
                order=index,
            )
            for index, case in enumerate(cases)
        ]
    )
    update_run_status(run.id, run.status, progress=0, message="已创建执行任务")
    return run


def create_suite_run(
    *,
    suite,
    environment_id: int,
    user=None,
    trigger: str = "manual",
    overrides: dict | None = None,
) -> TestRun:
    from apps.environments.models import Environment

    environment = Environment.objects.filter(
        id=environment_id, project=suite.project
    ).first()
    if environment is None:
        raise ValueError("执行环境不存在或不属于当前项目")

    case_ids = list(
        SuiteCase.objects.filter(suite=suite).order_by("order", "id").values_list(
            "case_id", flat=True
        )
    )
    from apps.testcases.models import TestCase

    case_map = {case.id: case for case in TestCase.objects.filter(id__in=case_ids)}
    cases = [case_map[case_id] for case_id in case_ids if case_id in case_map]

    run = create_run(
        project=suite.project,
        environment=environment,
        cases=cases,
        suite=suite,
        user=user,
        trigger=trigger,
        name=suite.name,
        options=_build_options(suite, overrides),
    )
    suite.last_run_at = timezone.now()
    suite.last_status = TestRun.Status.PENDING
    suite.save(update_fields=["last_run_at", "last_status"])
    return run


def create_single_case_run(
    *,
    case,
    environment_id: int,
    user=None,
    trigger: str = "manual",
) -> TestRun:
    from apps.environments.models import Environment

    environment = Environment.objects.filter(
        id=environment_id, project=case.project
    ).first()
    if environment is None:
        raise ValueError("执行环境不存在或不属于当前项目")
    return create_run(
        project=case.project,
        environment=environment,
        cases=[case],
        user=user,
        trigger=trigger,
        name=case.name,
        options=_build_options(),
    )


def enqueue_run(run: TestRun) -> TestRun:
    from apps.executions.tasks import run_test_run

    result = run_test_run.delay(run.id)
    task_id = getattr(result, "id", None)
    if task_id:
        run.celery_task_id = task_id
        run.save(update_fields=["celery_task_id"])
    update_run_status(run.id, run.status, progress=0, message="任务已进入队列")
    return run
