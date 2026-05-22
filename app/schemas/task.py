from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.domain.task import TaskStatus

TaskTitle = Annotated[str, Field(min_length=1, max_length=255)]
TaskDescription = Annotated[str, Field(min_length=1, max_length=4_000)]
TaskAssignee = Annotated[str, Field(min_length=1, max_length=255)]


class TaskCreate(BaseModel):
    title: TaskTitle
    description: TaskDescription
    assignee: TaskAssignee


class TaskStatusUpdate(BaseModel):
    status: TaskStatus


class TaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    description: str
    assignee: str
    status: TaskStatus
    created_at: datetime
    updated_at: datetime
