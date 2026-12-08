# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""What the owning modules say about references (`describe_refs`): todo itself never parses them."""

import logging
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from django_todo.models import Task
from django_todo.services.task_service import FieldError
from django_todo.signals import describe_refs

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RefInfo:
    label: str = ""
    phone: str = ""
    exists: bool = True


def describe(channel_idx: str, refs: Iterable[str]) -> dict[str, RefInfo]:
    """One `describe_refs` round for the non-empty references; a reference no receiver knows is left out.

    A failing receiver is logged and skipped: a list never breaks on another module's error.
    """
    wanted = {ref for ref in refs if ref}
    if not wanted:
        return {}
    described: dict[str, RefInfo] = {}
    for receiver, answer in describe_refs.send_robust(sender=Task, channel_idx=channel_idx, refs=wanted):
        if isinstance(answer, Exception):
            logger.error("event=todo.describe_refs failed receiver=%r", receiver, exc_info=answer)
            continue
        described.update(_infos(answer, wanted))
    return described


def _infos(answer: Any, wanted: set[str]) -> dict[str, RefInfo]:
    if not isinstance(answer, dict):
        return {}
    return {ref: _info(info) for ref, info in answer.items() if ref in wanted and isinstance(info, dict)}


def _info(info: dict[str, Any]) -> RefInfo:
    return RefInfo(
        label=str(info.get("label") or ""), phone=str(info.get("phone") or ""), exists=bool(info.get("exists", True))
    )


def describe_tasks(channel_idx: str, tasks: Iterable[Task]) -> dict[str, RefInfo]:
    """The contacts of the tasks and the subjects of those without a label, in one round."""
    tasks = list(tasks)
    refs = {task.contact_ref for task in tasks} | {task.subject_ref for task in tasks if not task.subject_label}
    return describe(channel_idx, refs)


def check(channel_idx: str, refs_by_field: dict[str, str]) -> dict[str, RefInfo]:
    """Describe the references of a request; raises `FieldError` on the first one its owner refuses (the subject
    does not exist in the channel, or the reference is malformed)."""
    described = describe(channel_idx, refs_by_field.values())
    for field, ref in refs_by_field.items():
        if ref in described and not described[ref].exists:
            raise FieldError(field, f"{ref} does not exist in this channel.")
    return described
