from __future__ import annotations

from typing import Protocol
from uuid import UUID

from app.domain.task import Task, TaskStatus


class TaskRepository(Protocol):
    def create(self, *, title: str, description: str, assignee: str) -> Task:
        ...

    def get(self, task_id: UUID) -> Task | None:
        ...

    def list(self, *, status: TaskStatus | None = None, assignee: str | None = None) -> list[Task]:
        ...

    def update_status(self, task_id: UUID, status: TaskStatus) -> Task | None:
        ...

    def delete(self, task_id: UUID) -> bool:
        ...


class InMemoryTaskRepository:
    def __init__(self) -> None:
        self._tasks: dict[UUID, Task] = {}

    def create(self, *, title: str, description: str, assignee: str) -> Task:
        task = Task(title=title, description=description, assignee=assignee)
        self._tasks[task.id] = task
        return task

    def get(self, task_id: UUID) -> Task | None:
        return self._tasks.get(task_id)

    def list(self, *, status: TaskStatus | None = None, assignee: str | None = None) -> list[Task]:
        result = list(self._tasks.values())
        if status is not None:
            result = [task for task in result if task.status == status]
        if assignee is not None:
            result = [task for task in result if task.assignee == assignee]
        return result

    def update_status(self, task_id: UUID, status: TaskStatus) -> Task | None:
        task = self._tasks.get(task_id)
        if task is None:
            return None
        task.set_status(status)
        return task

    def delete(self, task_id: UUID) -> bool:
        removed = self._tasks.pop(task_id, None)
        return removed is not None
