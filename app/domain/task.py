from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from uuid import UUID, uuid4


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class TaskStatus(StrEnum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    REVIEW = "review"
    DONE = "done"


STATUS_FLOW: dict[TaskStatus, TaskStatus | None] = {
    TaskStatus.TODO: TaskStatus.IN_PROGRESS,
    TaskStatus.IN_PROGRESS: TaskStatus.REVIEW,
    TaskStatus.REVIEW: TaskStatus.DONE,
    TaskStatus.DONE: None,
}


def is_valid_status_transition(current: TaskStatus, target: TaskStatus) -> bool:
    if current == target:
        return True
    return STATUS_FLOW[current] == target


@dataclass(slots=True)
class Task:
    title: str
    description: str
    assignee: str
    id: UUID = field(default_factory=uuid4)
    status: TaskStatus = TaskStatus.TODO
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)

    def set_status(self, status: TaskStatus) -> None:
        self.status = status
        self.updated_at = utc_now()
