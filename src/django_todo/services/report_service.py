# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Counts for team reports of the calling modules (leads' F13 team report)."""

from datetime import date, datetime, tzinfo

from django.db.models import Count
from django.db.models.functions import TruncDate

from django_todo.enums import Kind, Status
from django_todo.models import Task

# `{(done_by username, local day): {CallResult value: count}}`
ResultCounts = dict[tuple[str, date], dict[str, int]]


def phone_results_per_person_day(channel_idx: str, span: tuple[datetime, datetime], zone: tzinfo) -> ResultCounts:
    """Done phone tasks with a result, per person who closed them (`done_by`) and local day of `done_at` in `zone`,
    `span` start inclusive, end exclusive. Results with no task are absent. One GROUP BY query."""
    rows = (
        Task.objects.filter(channel_idx=channel_idx, kind=Kind.PHONE, status=Status.DONE)
        .filter(done_at__gte=span[0], done_at__lt=span[1])
        .exclude(result="")
        .exclude(done_by="")
        .annotate(day=TruncDate("done_at", tzinfo=zone))
        .order_by()
        .values("done_by", "day", "result")
        .annotate(count=Count("pk"))
        .values_list("done_by", "day", "result", "count")
    )
    counts: ResultCounts = {}
    for username, day, result, count in rows:
        counts.setdefault((username, day), {})[result] = count
    return counts
