"""Redis 统一访问层：环境配置缓存、任务状态、分布式锁。"""
from __future__ import annotations

import json
import logging
import time
import uuid
from typing import Any

import redis
from django.conf import settings

logger = logging.getLogger(__name__)

_client: redis.Redis | None = None


def get_client() -> redis.Redis:
    global _client
    if _client is None:
        _client = redis.Redis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=3,
            health_check_interval=30,
        )
    return _client


def cache_set_json(key: str, value: Any, ttl: int | None = None) -> None:
    try:
        get_client().set(key, json.dumps(value, ensure_ascii=False, default=str), ex=ttl)
    except redis.RedisError as exc:
        logger.warning("Redis 写入失败 %s: %s", key, exc)


def cache_get_json(key: str) -> Any:
    try:
        raw = get_client().get(key)
    except redis.RedisError as exc:
        logger.warning("Redis 读取失败 %s: %s", key, exc)
        return None
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


def cache_delete(*keys: str) -> None:
    if not keys:
        return
    try:
        get_client().delete(*keys)
    except redis.RedisError as exc:
        logger.warning("Redis 删除失败 %s: %s", keys, exc)


_RELEASE_LUA = """
if redis.call('get', KEYS[1]) == ARGV[1] then
    return redis.call('del', KEYS[1])
end
return 0
"""


class RedisLock:
    """基于 Redis SET NX 的分布式锁，避免同一任务被重复执行。"""

    def __init__(
        self,
        key: str,
        timeout: int = 300,
        blocking: bool = True,
        retry_interval: float = 0.2,
        retry_timeout: float = 10,
    ) -> None:
        self.key = f"lock:{key}"
        self.timeout = timeout
        self.blocking = blocking
        self.retry_interval = retry_interval
        self.retry_timeout = retry_timeout
        self.token = uuid.uuid4().hex
        self.acquired = False

    def acquire(self) -> bool:
        deadline = time.monotonic() + self.retry_timeout
        while True:
            try:
                acquired = bool(
                    get_client().set(self.key, self.token, nx=True, ex=self.timeout)
                )
            except redis.RedisError as exc:
                logger.error("获取分布式锁失败 %s: %s", self.key, exc)
                acquired = False
            if acquired:
                self.acquired = True
                return True
            if not self.blocking or time.monotonic() >= deadline:
                return False
            time.sleep(self.retry_interval)

    def release(self) -> None:
        if not self.acquired:
            return
        try:
            get_client().eval(_RELEASE_LUA, 1, self.key, self.token)
        except redis.RedisError as exc:
            logger.warning("释放分布式锁失败 %s: %s", self.key, exc)
        finally:
            self.acquired = False

    def __enter__(self) -> "RedisLock":
        if not self.acquire():
            raise RuntimeError(f"资源被占用：{self.key}")
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.release()
