# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Assignment notice: a person who gives an open task to someone else notifies that someone (bell only)."""

import logging

from django.apps import apps
from django.db import transaction
from django.utils import timezone

from django_todo.enums import Kind, Status
from django_todo.models import Task
from django_todo.services.reminder_service import REMIND_ROLE, SEVERITY

logger = logging.getLogger(__name__)


def announce(task: Task, *, assigned_by: int) -> None:
    """On commit, notify the task's owner unless the owner is `assigned_by` (a user id), nobody or the task is
    closed. Without django_notifications nothing happens; a failure is logged, never raised."""
    if task.owner_id is None or task.owner_id == assigned_by or task.status != Status.OPEN:
        return
    if apps.is_installed("django_notifications"):
        transaction.on_commit(lambda: _notify(task))


def title_of(task: Task) -> str:
    """Kind, the subject's label and the due day; never the free text (title, note), which may name a person."""
    title = f"{Kind(task.kind).label} task for you"
    if task.subject_label:
        title = f"{title}: {task.subject_label}"
    if task.due_at is not None:
        title = f"{title}, due {timezone.localdate(task.due_at).isoformat()}"
    return title[:200]


def _notify(task: Task) -> None:
    # Lazy: the notifications module is a soft dependency.
    from django_notifications.services.notify_service import notify

    try:
        notify(
            channel_idx=task.channel_idx, recipient_role=REMIND_ROLE, recipient_user_id=task.owner_id,
            escalate=False, severity=SEVERITY, subject_ref=task.subject_ref, title=title_of(task),
        )  # fmt: skip
    except Exception:  # noqa: BLE001 — a lost notice must never fail the request that assigned the task
        logger.exception("event=todo.assign notice_lost channel=%s task=%s", task.channel_idx, task.pk)
