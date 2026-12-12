# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Signals of django_todo, all with `sender=Task`.

`task_created`, `task_closed` and `task_reopened` are sent on commit with `task=<Task>`; `task_closed` also carries
`result` (a `CallResult` value of a done phone task, else "").

`describe_refs` is sent synchronously with `channel_idx=<str>` and `refs=<set[str]>`. A receiver that owns some of
the references returns `{ref: {"label": str, "phone": str, "exists": bool}}` for them, scoped to the channel, and
leaves the others out. `exists: False` refuses the reference when a person creates a task; a reference no receiver
answers for is accepted (todo never parses references).
"""

from django.dispatch import Signal

# A new task was created (never for a dedup hit that returned an existing open task).
task_created = Signal()
# A task was closed: `status` is `done` or `cancelled`; `result` is the call result.
task_closed = Signal()
# A done or cancelled task is open again.
task_reopened = Signal()
# The owning modules describe references: label, phone, whether the subject exists in the channel.
describe_refs = Signal()
