from __future__ import annotations

import json
import logging
import os
from hashlib import sha256
from typing import Any, Protocol

from redis import Redis
from redis.exceptions import RedisError

from app.domain import TaskStatus

logger = logging.getLogger(__name__)


class TaskListCache(Protocol):
    def get(self, *, status: TaskStatus | None, assignee: str | None) -> list[dict[str, Any]] | None:
        ...

    def set(self, *, status: TaskStatus | None, assignee: str | None, payload: list[dict[str, Any]]) -> None:
        ...

    def invalidate(self) -> None:
        ...


class NoopTaskListCache:
    def get(self, *, status: TaskStatus | None, assignee: str | None) -> list[dict[str, Any]] | None:
        return None

    def set(self, *, status: TaskStatus | None, assignee: str | None, payload: list[dict[str, Any]]) -> None:
        return None

    def invalidate(self) -> None:
        return None


class RedisTaskListCache:
    def __init__(
        self,
        client: Redis,
        *,
        ttl_seconds: int,
        key_prefix: str = "tasks:list",
    ) -> None:
        self._client = client
        self._ttl_seconds = max(1, ttl_seconds)
        self._key_prefix = key_prefix
        self._keys_registry = f"{key_prefix}:keys"

    def _key(self, *, status: TaskStatus | None, assignee: str | None) -> str:
        payload = {
            "status": status.value if status is not None else None,
            "assignee": assignee,
        }
        digest = sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
        return f"{self._key_prefix}:{digest}"

    def get(self, *, status: TaskStatus | None, assignee: str | None) -> list[dict[str, Any]] | None:
        key = self._key(status=status, assignee=assignee)
        try:
            cached = self._client.get(key)
        except RedisError as exc:
            logger.warning("Failed to read tasks list cache from Redis: %s", exc)
            return None

        if cached is None:
            return None

        try:
            data = json.loads(cached)
        except json.JSONDecodeError:
            return None
        if not isinstance(data, list):
            return None
        return data

    def set(self, *, status: TaskStatus | None, assignee: str | None, payload: list[dict[str, Any]]) -> None:
        key = self._key(status=status, assignee=assignee)
        try:
            encoded = json.dumps(payload, ensure_ascii=True, separators=(",", ":"))
            pipeline = self._client.pipeline()
            pipeline.setex(key, self._ttl_seconds, encoded)
            pipeline.sadd(self._keys_registry, key)
            pipeline.execute()
        except RedisError as exc:
            logger.warning("Failed to write tasks list cache to Redis: %s", exc)

    def invalidate(self) -> None:
        try:
            keys = self._client.smembers(self._keys_registry)
            if keys:
                self._client.delete(*keys)
            self._client.delete(self._keys_registry)
        except RedisError as exc:
            logger.warning("Failed to invalidate tasks list cache in Redis: %s", exc)


def _is_enabled(raw_value: str) -> bool:
    return raw_value.strip().lower() in {"1", "true", "yes", "on"}


def build_task_list_cache_from_env() -> TaskListCache:
    if not _is_enabled(os.getenv("TASK_LIST_CACHE_ENABLED", "true")):
        return NoopTaskListCache()

    redis_url = os.getenv("REDIS_URL", "redis://redis:6379/0")
    ttl_seconds = int(os.getenv("TASK_LIST_CACHE_TTL_SECONDS", "30"))
    client = Redis.from_url(
        redis_url,
        decode_responses=True,
        socket_connect_timeout=0.5,
        socket_timeout=0.5,
    )
    return RedisTaskListCache(client=client, ttl_seconds=ttl_seconds)
