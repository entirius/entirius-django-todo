# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Phone work: the call result and its next attempt, result counts, references described by their module (list
rows, labels, refusals), the assignment notice."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from django.utils import timezone

from django_todo.models import Task
from django_todo.services import report_service, task_service
from django_todo.signals import describe_refs, task_closed
from tests.conftest import CHANNEL_IDX, api_url, make_task

pytestmark = pytest.mark.django_db
CREATE = {"subject_ref": "leads.Company:42", "kind": "phone", "title": "Call the owner"}
KNOWN = {
    "leads.Company:42": {"label": "Example Ltd", "phone": "", "exists": True},
    "leads.Contact:7": {"label": "Jan Kowalski", "phone": "+48 600 000 000", "exists": True},
    "leads.Company:999": {"label": "", "phone": "", "exists": False},
}


@pytest.fixture
def directory():
    """A module owning `leads.*` references; yields the ref sets it was asked about, one per round."""
    rounds = []

    def receiver(sender, channel_idx, refs, **kwargs):
        rounds.append(set(refs))
        return {ref: KNOWN[ref] for ref in refs if ref in KNOWN}

    describe_refs.connect(receiver, weak=False)
    yield rounds
    describe_refs.disconnect(receiver)


@pytest.fixture
def bell(db):
    notifications = pytest.importorskip("django_notifications.models")
    notifications.Channel.objects.create(idx=CHANNEL_IDX, label="Default Europe")
    return notifications.Notification.objects


def test_done_of_a_phone_task_needs_a_result_and_opens_the_next_attempt(
    staff_api, other_staff, directory, django_capture_on_commit_callbacks
):
    task = make_task(owner_id=other_staff.pk)
    url = api_url(f"tasks/{task.pk}/done/")
    refused = staff_api.post(url, {"outcome": "Voicemail."}, format="json")
    results = []

    def receiver(sender, task, result, **kwargs):
        results.append(result)

    next_at = timezone.now() + timedelta(days=2)
    body = {"result": "not_answered", "outcome": "Voicemail.", "contact_ref": "leads.Contact:7"}
    task_closed.connect(receiver)
    try:
        with django_capture_on_commit_callbacks(execute=True):
            done = staff_api.post(url, {**body, "next_attempt_at": next_at.isoformat()}, format="json").json()
    finally:
        task_closed.disconnect(receiver)

    assert (refused.status_code, refused.json()["details"][0]["field"]) == (400, "result")
    assert (done["status"], done["result"], done["outcome"]) == ("done", "not_answered", "Voicemail.")
    assert (done["contact_ref"], done["contact_name"], done["contact_phone"]) == (
        "leads.Contact:7", "Jan Kowalski", "+48 600 000 000"
    )  # fmt: skip
    follow_up = Task.objects.get(follows=task)
    assert (follow_up.kind, follow_up.title, follow_up.status, follow_up.owner_id) == (
        "phone", "Call again", "open", other_staff.pk
    )  # fmt: skip
    assert (follow_up.due_at, follow_up.contact_ref, follow_up.subject_label) == (
        next_at,
        "leads.Contact:7",
        "Example Ltd",
    )
    assert results == ["not_answered"]


def test_a_logged_call_is_one_request_and_a_refused_result_creates_nothing(staff_api, directory):
    logged = staff_api.post(api_url("tasks/"), {**CREATE, "done": {"result": "answered"}}, format="json")
    refused = staff_api.post(
        api_url("tasks/"), {**CREATE, "kind": "mail", "done": {"result": "answered"}}, format="json"
    )

    assert logged.status_code == 201
    assert (logged.json()["status"], logged.json()["result"], logged.json()["subject_label"]) == (
        "done", "answered", "Example Ltd"
    )  # fmt: skip
    assert (refused.status_code, refused.json()["details"][0]["field"]) == (400, "result")
    assert Task.objects.count() == 1


def test_phone_results_are_counted_per_person_and_local_day():
    warsaw = ZoneInfo("Europe/Warsaw")
    for result, actor in [
        ("not_answered", "anna"),
        ("not_answered", "anna"),
        ("answered", "anna"),
        ("answered", "piotr"),
    ]:
        task_service.close(make_task(), outcome="", actor=actor, result=result)
    task_service.close(make_task(), outcome="legacy, no result", actor="anna")
    task_service.close(make_task(kind="todo"), outcome="", actor="anna")
    today = timezone.now().astimezone(warsaw).date()
    start = datetime.combine(today, datetime.min.time(), tzinfo=warsaw)

    counts = report_service.phone_results_per_person_day(CHANNEL_IDX, (start, start + timedelta(days=1)), warsaw)
    before = report_service.phone_results_per_person_day(CHANNEL_IDX, (start - timedelta(days=1), start), warsaw)

    assert counts == {("anna", today): {"not_answered": 2, "answered": 1}, ("piotr", today): {"answered": 1}}
    assert before == {}


def test_list_rows_carry_the_contact_and_label_from_one_describe_round(staff_api, staff, directory):
    make_task(owner_id=staff.pk, contact_ref="leads.Contact:7")
    make_task(owner_id=staff.pk, subject_label="")
    make_task(owner_id=staff.pk, kind="mail")

    rows = staff_api.get(api_url("tasks/"), {"kind": "phone"}).json()["results"]

    assert [(row["subject_label"], row["contact_name"], row["contact_phone"]) for row in rows] == [
        ("Example Ltd", "Jan Kowalski", "+48 600 000 000"),
        ("Example Ltd", "", ""),
    ]
    assert directory == [{"leads.Contact:7", "leads.Company:42"}]


def test_create_takes_the_label_from_the_reference_and_refuses_a_missing_one(staff_api, directory):
    labelled = staff_api.post(api_url("tasks/"), CREATE, format="json").json()
    unknown = staff_api.post(api_url("tasks/"), {**CREATE, "subject_ref": "crm.Lead:1"}, format="json")
    missing = staff_api.post(api_url("tasks/"), {**CREATE, "subject_ref": "leads.Company:999"}, format="json")
    bad_contact = staff_api.post(api_url("tasks/"), {**CREATE, "contact_ref": "leads.Company:999"}, format="json")

    assert labelled["subject_label"] == "Example Ltd"
    assert (unknown.status_code, unknown.json()["subject_label"]) == (201, "")
    assert (missing.status_code, missing.json()["details"][0]["field"]) == (400, "subject_ref")
    assert (bad_contact.status_code, bad_contact.json()["details"][0]["field"]) == (400, "contact_ref")
    assert Task.objects.count() == 2


def test_a_task_given_to_someone_else_notifies_them_never_yourself(
    staff_api, staff, other_staff, bell, django_capture_on_commit_callbacks
):
    due = datetime(2026, 12, 10, 9, 0, tzinfo=UTC).isoformat()
    with django_capture_on_commit_callbacks(execute=True):
        theirs = staff_api.post(
            api_url("tasks/"), {**CREATE, "subject_label": "Example Ltd", "owner_id": other_staff.pk, "due_at": due},
            format="json",
        ).json()  # fmt: skip
        mine = staff_api.post(api_url("tasks/"), {**CREATE, "subject_label": "Example Ltd"}, format="json").json()
        staff_api.patch(api_url(f"tasks/{mine['id']}/"), {"owner_id": other_staff.pk}, format="json")

    notices = list(bell.order_by("pk").values_list("recipient_user_id", "title", "subject_ref"))
    assert notices == [
        (other_staff.pk, "Phone task for you: Example Ltd, due 2026-12-10", "leads.Company:42"),
        (other_staff.pk, "Phone task for you: Example Ltd", "leads.Company:42"),
    ]
    assert theirs["owner"]["id"] == other_staff.pk


def test_a_lost_assignment_notice_never_fails_the_task(
    staff_api, other_staff, caplog, django_capture_on_commit_callbacks
):
    pytest.importorskip("django_notifications.models")  # no notifications Channel: notify() refuses
    with django_capture_on_commit_callbacks(execute=True):
        created = staff_api.post(api_url("tasks/"), {**CREATE, "owner_id": other_staff.pk}, format="json")

    assert created.status_code == 201
    assert Task.objects.filter(pk=created.json()["id"]).exists()
    assert "notice_lost" in caplog.text


def test_result_is_refused_on_other_kinds_and_unknown_values():
    with pytest.raises(task_service.FieldError):
        task_service.close(make_task(kind="mail"), outcome="", actor="anna", result="answered")
    with pytest.raises(task_service.FieldError):
        task_service.close(make_task(), outcome="", actor="anna", result="busy")
