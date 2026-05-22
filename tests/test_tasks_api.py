from __future__ import annotations

from copy import deepcopy
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.domain import TaskStatus
from app.main import app, get_task_list_cache, get_task_repository
from app.repositories import InMemoryTaskRepository


class SpyTaskListCache:
    def __init__(self) -> None:
        self._store: dict[tuple[str | None, str | None], list[dict]] = {}
        self.get_calls = 0
        self.set_calls = 0
        self.invalidate_calls = 0

    def _key(self, status: TaskStatus | None, assignee: str | None) -> tuple[str | None, str | None]:
        return (status.value if status is not None else None, assignee)

    def get(self, *, status: TaskStatus | None, assignee: str | None) -> list[dict] | None:
        self.get_calls += 1
        value = self._store.get(self._key(status, assignee))
        return deepcopy(value) if value is not None else None

    def set(self, *, status: TaskStatus | None, assignee: str | None, payload: list[dict]) -> None:
        self.set_calls += 1
        self._store[self._key(status, assignee)] = deepcopy(payload)

    def invalidate(self) -> None:
        self.invalidate_calls += 1
        self._store.clear()


@pytest.fixture()
def client() -> TestClient:
    repository = InMemoryTaskRepository()
    cache = SpyTaskListCache()
    app.dependency_overrides[get_task_repository] = lambda: repository
    app.dependency_overrides[get_task_list_cache] = lambda: cache
    app.state.test_cache = cache
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    del app.state.test_cache


def error_message(response) -> str:
    return response.json()["error"]["message"]


def test_create_task_returns_201_and_payload(client: TestClient) -> None:
    response = client.post(
        "/tasks",
        json={
            "title": "Prepare API contract",
            "description": "Describe request and response schemas",
            "assignee": "maksim",
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "Prepare API contract"
    assert body["description"] == "Describe request and response schemas"
    assert body["assignee"] == "maksim"
    assert body["status"] == "todo"
    assert body["id"]
    assert body["created_at"]
    assert body["updated_at"]


def test_get_task_by_id_and_404_for_unknown_id(client: TestClient) -> None:
    created = client.post(
        "/tasks",
        json={
            "title": "Implement read endpoint",
            "description": "Add GET /tasks/{id}",
            "assignee": "dev-1",
        },
    )
    created_id = created.json()["id"]

    get_response = client.get(f"/tasks/{created_id}")
    assert get_response.status_code == 200
    assert get_response.json()["id"] == created_id

    unknown_id = uuid4()
    not_found_response = client.get(f"/tasks/{unknown_id}")
    assert not_found_response.status_code == 404
    assert "not found" in error_message(not_found_response).lower()


def test_list_tasks_with_filters(client: TestClient) -> None:
    first = client.post(
        "/tasks",
        json={
            "title": "Task 1",
            "description": "Description 1",
            "assignee": "alice",
        },
    ).json()
    second = client.post(
        "/tasks",
        json={
            "title": "Task 2",
            "description": "Description 2",
            "assignee": "bob",
        },
    ).json()
    third = client.post(
        "/tasks",
        json={
            "title": "Task 3",
            "description": "Description 3",
            "assignee": "alice",
        },
    ).json()

    assert client.patch(f"/tasks/{first['id']}/status", json={"status": "in_progress"}).status_code == 200
    assert client.patch(f"/tasks/{second['id']}/status", json={"status": "in_progress"}).status_code == 200
    assert client.patch(f"/tasks/{second['id']}/status", json={"status": "review"}).status_code == 200
    assert client.patch(f"/tasks/{third['id']}/status", json={"status": "in_progress"}).status_code == 200
    assert client.patch(f"/tasks/{third['id']}/status", json={"status": "review"}).status_code == 200

    all_tasks = client.get("/tasks")
    assert all_tasks.status_code == 200
    assert len(all_tasks.json()) == 3

    review_tasks = client.get("/tasks?status=review")
    assert review_tasks.status_code == 200
    review_ids = {item["id"] for item in review_tasks.json()}
    assert review_ids == {second["id"], third["id"]}

    alice_tasks = client.get("/tasks?assignee=alice")
    assert alice_tasks.status_code == 200
    alice_ids = {item["id"] for item in alice_tasks.json()}
    assert alice_ids == {first["id"], third["id"]}

    combined = client.get("/tasks?status=review&assignee=alice")
    assert combined.status_code == 200
    combined_payload = combined.json()
    assert len(combined_payload) == 1
    assert combined_payload[0]["id"] == third["id"]


def test_list_tasks_with_filters_returns_empty_list(client: TestClient) -> None:
    client.post(
        "/tasks",
        json={
            "title": "Only task",
            "description": "Single task for empty filter case",
            "assignee": "alice",
        },
    )
    response = client.get("/tasks?status=done&assignee=bob")
    assert response.status_code == 200
    assert response.json() == []


def test_update_task_status_valid_transition(client: TestClient) -> None:
    created = client.post(
        "/tasks",
        json={
            "title": "Move task",
            "description": "Status should move to in_progress",
            "assignee": "dev-2",
        },
    ).json()

    response = client.patch(
        f"/tasks/{created['id']}/status",
        json={"status": "in_progress"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == created["id"]
    assert body["status"] == "in_progress"


def test_update_task_status_rejects_skipped_transition(client: TestClient) -> None:
    created = client.post(
        "/tasks",
        json={
            "title": "Skip transition",
            "description": "todo -> review should fail",
            "assignee": "dev-4",
        },
    ).json()

    response = client.patch(
        f"/tasks/{created['id']}/status",
        json={"status": "review"},
    )
    assert response.status_code == 409
    assert "invalid status transition" in error_message(response).lower()


def test_update_task_status_rejects_transition_back_from_done(client: TestClient) -> None:
    created = client.post(
        "/tasks",
        json={
            "title": "Complete task",
            "description": "Move to done and try to rollback",
            "assignee": "dev-3",
        },
    ).json()

    transitions = ["in_progress", "review", "done"]
    for status_value in transitions:
        transition_response = client.patch(
            f"/tasks/{created['id']}/status",
            json={"status": status_value},
        )
        assert transition_response.status_code == 200

    rollback = client.patch(
        f"/tasks/{created['id']}/status",
        json={"status": "review"},
    )
    assert rollback.status_code == 409
    assert "cannot be moved back" in error_message(rollback).lower()


def test_delete_task_success_and_follow_up_get_not_found(client: TestClient) -> None:
    created = client.post(
        "/tasks",
        json={
            "title": "Delete me",
            "description": "Task should be removed",
            "assignee": "dev-5",
        },
    ).json()

    delete_response = client.delete(f"/tasks/{created['id']}")
    assert delete_response.status_code == 204
    assert delete_response.text == ""

    get_response = client.get(f"/tasks/{created['id']}")
    assert get_response.status_code == 404
    assert "not found" in error_message(get_response).lower()


def test_delete_task_returns_404_for_unknown_id(client: TestClient) -> None:
    unknown_id = uuid4()
    response = client.delete(f"/tasks/{unknown_id}")
    assert response.status_code == 404
    assert "not found" in error_message(response).lower()


def test_validation_error_response_has_clear_structure(client: TestClient) -> None:
    response = client.post(
        "/tasks",
        json={
            "title": "",
            "description": "desc",
            "assignee": "dev-6",
        },
    )
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["message"] == "Request validation failed"
    assert isinstance(body["error"]["details"], list)
    assert body["error"]["details"]


def test_list_tasks_cache_hit_and_miss(client: TestClient) -> None:
    client.post(
        "/tasks",
        json={
            "title": "Cached item",
            "description": "Should appear in list",
            "assignee": "cache-user",
        },
    )
    cache: SpyTaskListCache = app.state.test_cache

    first = client.get("/tasks?assignee=cache-user")
    assert first.status_code == 200
    assert len(first.json()) == 1
    assert cache.get_calls == 1
    assert cache.set_calls == 1

    second = client.get("/tasks?assignee=cache-user")
    assert second.status_code == 200
    assert len(second.json()) == 1
    assert cache.get_calls == 2
    assert cache.set_calls == 1


def test_mutations_invalidate_list_cache(client: TestClient) -> None:
    created = client.post(
        "/tasks",
        json={
            "title": "Invalidate cache",
            "description": "Mutation should invalidate list cache",
            "assignee": "cache-user-2",
        },
    ).json()
    cache: SpyTaskListCache = app.state.test_cache

    warmup = client.get("/tasks")
    assert warmup.status_code == 200
    invalidate_before = cache.invalidate_calls

    status_response = client.patch(
        f"/tasks/{created['id']}/status",
        json={"status": "in_progress"},
    )
    assert status_response.status_code == 200
    assert cache.invalidate_calls == invalidate_before + 1

    delete_response = client.delete(f"/tasks/{created['id']}")
    assert delete_response.status_code == 204
    assert cache.invalidate_calls == invalidate_before + 2
