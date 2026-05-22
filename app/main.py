from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Response, status
from fastapi.exceptions import RequestValidationError

from app.cache import TaskListCache, build_task_list_cache_from_env
from app.domain import TaskStatus, is_valid_status_transition
from app.errors import (
    http_exception_handler,
    make_http_error,
    request_validation_exception_handler,
)
from app.repositories import InMemoryTaskRepository, TaskRepository
from app.schemas import TaskCreate, TaskRead, TaskStatusUpdate

app = FastAPI(title="Task Service")
app.add_exception_handler(HTTPException, http_exception_handler)
app.add_exception_handler(RequestValidationError, request_validation_exception_handler)
task_repository = InMemoryTaskRepository()
task_list_cache = build_task_list_cache_from_env()


def get_task_repository() -> TaskRepository:
    return task_repository


def get_task_list_cache() -> TaskListCache:
    return task_list_cache


@app.get("/health", tags=["health"])
def healthcheck() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/tasks", response_model=TaskRead, status_code=status.HTTP_201_CREATED, tags=["tasks"])
def create_task(
    payload: TaskCreate,
    repository: TaskRepository = Depends(get_task_repository),
    cache: TaskListCache = Depends(get_task_list_cache),
) -> TaskRead:
    task = repository.create(
        title=payload.title,
        description=payload.description,
        assignee=payload.assignee,
    )
    cache.invalidate()
    return TaskRead.model_validate(task)


@app.get("/tasks", response_model=list[TaskRead], tags=["tasks"])
def list_tasks(
    status: TaskStatus | None = None,
    assignee: str | None = None,
    repository: TaskRepository = Depends(get_task_repository),
    cache: TaskListCache = Depends(get_task_list_cache),
) -> list[TaskRead]:
    cached_payload = cache.get(status=status, assignee=assignee)
    if cached_payload is not None:
        return [TaskRead.model_validate(item) for item in cached_payload]

    tasks = repository.list(status=status, assignee=assignee)
    response_payload = [TaskRead.model_validate(task) for task in tasks]
    cache.set(
        status=status,
        assignee=assignee,
        payload=[item.model_dump(mode="json") for item in response_payload],
    )
    return response_payload


@app.get("/tasks/{task_id}", response_model=TaskRead, tags=["tasks"])
def get_task(task_id: UUID, repository: TaskRepository = Depends(get_task_repository)) -> TaskRead:
    task = repository.get(task_id)
    if task is None:
        raise make_http_error(status.HTTP_404_NOT_FOUND, f"Task with id '{task_id}' not found")
    return TaskRead.model_validate(task)


@app.patch("/tasks/{task_id}/status", response_model=TaskRead, tags=["tasks"])
def update_task_status(
    task_id: UUID,
    payload: TaskStatusUpdate,
    repository: TaskRepository = Depends(get_task_repository),
    cache: TaskListCache = Depends(get_task_list_cache),
) -> TaskRead:
    task = repository.get(task_id)
    if task is None:
        raise make_http_error(status.HTTP_404_NOT_FOUND, f"Task with id '{task_id}' not found")

    if not is_valid_status_transition(task.status, payload.status):
        if task.status == TaskStatus.DONE:
            raise make_http_error(status.HTTP_409_CONFLICT, "Task in status 'done' cannot be moved back")
        raise make_http_error(
            status.HTTP_409_CONFLICT,
            f"Invalid status transition: '{task.status.value}' -> '{payload.status.value}'",
        )

    updated = repository.update_status(task_id, payload.status)
    if updated is None:
        raise make_http_error(status.HTTP_404_NOT_FOUND, f"Task with id '{task_id}' not found")
    cache.invalidate()
    return TaskRead.model_validate(updated)


@app.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["tasks"])
def delete_task(
    task_id: UUID,
    repository: TaskRepository = Depends(get_task_repository),
    cache: TaskListCache = Depends(get_task_list_cache),
) -> Response:
    deleted = repository.delete(task_id)
    if not deleted:
        raise make_http_error(status.HTTP_404_NOT_FOUND, f"Task with id '{task_id}' not found")
    cache.invalidate()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
