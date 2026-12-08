# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""What a person does through the API: references checked and the label filled in by their owning module, the new
owner notified, a task closed with its call result and the next attempt opened. Writes through `task_service`."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from django.contrib.auth.models import AbstractBaseUser
from django.db import transaction

from django_todo.enums import Kind
from django_todo.models import Task
from django_todo.services import assignment_service, ref_service, task_service
from django_todo.services.task_service import FieldError

MANUAL_SOURCE = "manual"
NEXT_ATTEMPT_SOURCE = "manual.next_attempt"
NEXT_ATTEMPT_TITLE = "Call again"


@dataclass(frozen=True)
class Completion:
    """How a task ended: the note (stored as `outcome`), the call result of a phone task, who was called
    (`None` = unchanged) and when to try again (opens the next phone task)."""

    outcome: str = ""
    result: str = ""
    contact_ref: str | None = None
    next_attempt_at: datetime | None = None


def create(
    channel_idx: str, fields: dict[str, Any], *, actor: AbstractBaseUser, done: Completion | None = None
) -> Task:
    """A task from the create request `fields`; with `done`, created already done (a logged call) in one
    transaction. Raises `FieldError` / `ValueError` for a refused reference, owner, kind or result."""
    refs = {"subject_ref": fields["subject_ref"], "contact_ref": fields.get("contact_ref", "")}
    described = ref_service.check(channel_idx, refs)
    if not fields.get("subject_label") and (subject := described.get(fields["subject_ref"])):
        fields = {**fields, "subject_label": subject.label}
    with transaction.atomic():
        task = task_service.create(
            channel_idx=channel_idx, created_by=actor.get_username(), source=MANUAL_SOURCE, **fields
        )
        if done is not None:
            return complete(task, done, actor=actor)
    assignment_service.announce(task, assigned_by=actor.pk)
    return task


def update(task: Task, updates: dict[str, Any], *, actor: AbstractBaseUser) -> Task:
    """Whitelisted edit (`task_service.update`); a new owner other than the actor is notified."""
    owner_before = task.owner_id
    task = task_service.update(task, updates)
    if task.owner_id != owner_before:
        assignment_service.announce(task, assigned_by=actor.pk)
    return task


def complete(task: Task, done: Completion, *, actor: AbstractBaseUser) -> Task:
    """Close the task with its completion. A phone task needs a result; only a phone task takes a result or a
    next attempt. Raises `FieldError`, or `TaskStateError` when the task is not open."""
    _check_completion(task, done)
    if done.contact_ref:
        ref_service.check(task.channel_idx, {"contact_ref": done.contact_ref})
    with transaction.atomic():
        closed = task_service.close(
            task, outcome=done.outcome, actor=actor.get_username(), result=done.result, contact_ref=done.contact_ref
        )
        if done.next_attempt_at is not None:
            _open_next_attempt(closed, done.next_attempt_at, actor)
    return closed


def _check_completion(task: Task, done: Completion) -> None:
    if task.kind == Kind.PHONE and not done.result:
        raise FieldError("result", "A phone task needs a call result.")
    if task.kind != Kind.PHONE and done.next_attempt_at is not None:
        raise FieldError("next_attempt_at", "Only a phone task opens a next attempt.")


def _open_next_attempt(task: Task, due_at: datetime, actor: AbstractBaseUser) -> Task:
    """The next phone task: same subject and contact, the task's owner (the actor when it had none)."""
    owner_id = task.owner_id if task.owner_id is not None else actor.pk
    try:
        follow_up = task_service.create(
            channel_idx=task.channel_idx, subject_ref=task.subject_ref, subject_label=task.subject_label,
            contact_ref=task.contact_ref, kind=Kind.PHONE, title=NEXT_ATTEMPT_TITLE, due_at=due_at,
            owner_id=owner_id, created_by=actor.get_username(), source=NEXT_ATTEMPT_SOURCE, follows=task,
        )  # fmt: skip
    except ValueError as exc:
        raise FieldError("next_attempt_at", str(exc)) from None
    assignment_service.announce(follow_up, assigned_by=actor.pk)
    return follow_up
