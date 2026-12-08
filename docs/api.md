---
title: Admin API
description: Tasks of a channel and the caller's day — list, create, detail, edit, done, cancel, reopen, today; auth and errors.
---

Eight operations under `/api/todo/v2/admin/<channel_idx>/` (the host mounts `django_todo.urls`). Views are thin
(`api/admin/views/task_views.py`): parse into a Pydantic schema, call `services.manual_service` (writes) or
`services.task_service` (reads), serialise. The
static spec is `docs/openapi.yaml`.

## Auth

| | |
|---|---|
| Authentication | `JWTAuthentication` — declared on the view, never inherited from the host defaults |
| Permission | `IsAdminUser` (staff) |
| Access area | `todo.tasks` (sensitive `pii`) on every view — reads need `read`, writes `write` |
| Throttle | none of its own; the host's defaults apply |

Every staff user with the area sees every task of the channel; `owner` is a filter, not a boundary.

## Endpoints

| Method | Path | Body / query | Response |
|---|---|---|---|
| GET | `tasks/` | `owner` (`me`, `none`, a user id), `status`, `due` (`overdue`, `today`, `upcoming`, `none`), `subject_ref`, `kind`, `tz`, `page`, `page_size` (≤ 100, default 20) | `TaskListResponse` — `count`, `next`, `previous`, `results`, soonest due first, no deadline last |
| POST | `tasks/` | `TaskCreateRequest` — `subject_ref`, `title` required; `subject_label` (empty = the label from the reference), `contact_ref`, `kind` (default `todo`), `note`, `due_at` (with an offset), `owner_id` (omitted = the caller, null = nobody), `done` (a `TaskCompletion`: created already done — "Log a call") | 201 `TaskResponse`; `created_by` = the caller, `source` = `manual`; an owner other than the caller is notified |
| GET | `tasks/<id>/` | — | `TaskResponse` |
| PATCH | `tasks/<id>/` | `TaskUpdateRequest` — any of `title`, `note`, `due_at`, `kind`, `owner_id` | `TaskResponse`; a new `due_at` is reminded again; a new owner other than the caller is notified |
| POST | `tasks/<id>/done/` | `TaskDoneRequest` — `TaskCompletion` + `contact_ref` (who was called; omitted = unchanged) | `TaskResponse` with `status` `done`; emits `task_closed` with `result` |
| POST | `tasks/<id>/cancel/` | `{reason}` (stored as `outcome`) | `TaskResponse` with `status` `cancelled`; emits `task_closed` |
| POST | `tasks/<id>/reopen/` | — | `TaskResponse` with `status` `open`; emits `task_reopened` |
| GET | `today/` | `tz` | `TodayResponse` — `overdue`, `today`, `upcoming_7d` counts of the caller's open tasks, `results`: the first 50 overdue and today tasks, oldest due first |

There is no DELETE (405): a mistake is cancelled.

`TaskCompletion`: `outcome` (the note, default ""), `result` (`not_answered`, `answered`, `call_back`,
`wrong_number`, `not_interested`, `meeting_booked`), `next_attempt_at` (with an offset). A phone task needs `result`;
only a phone task takes `result` and `next_attempt_at`. `next_attempt_at` opens the next open phone task "Call
again", due then, same subject, label and contact, for the closed task's owner (the caller when it had none),
`source` `manual.next_attempt`, `follows_id` = the closed task. The create, the close and the next attempt are one
transaction.

`TaskResponse`: `id, subject_ref, subject_label, contact_ref, kind, title, note, due_at, owner{id, username, name}
| null, status, outcome, result, follows_id, done_at, done_by, created_by, source, created, contact_name,
contact_phone`. Times are ISO 8601 in UTC. `contact_name`, `contact_phone` and an empty `subject_label` come from
the module owning the reference (`describe_refs`, one round per response or page); empty when no module answers or
the contact is anonymised.

## Errors

The v2 error shape (`error`, `message`, `debug_id`, `details[]`) of `django_utils.api.v2_errors`.

| Status | When |
|---|---|
| 400 | a body or query that fails its schema (unknown field, bad `kind`, a `due_at` without an offset, an unknown `tz`, `owner` not `me`/`none`/digits — `location` `query` for the list); an owner that is not an active staff user (`field` `owner_id`); a reference its owning module refuses, missing in the channel or malformed (`field` `subject_ref` / `contact_ref`); a phone task closed without `result`, a `result` or `next_attempt_at` on another kind (`field` `result` / `next_attempt_at`) |
| 401 / 403 | no or bad JWT / not staff or without the `todo.tasks` level |
| 404 | an unknown task or another channel's |
| 409 `CONFLICT` | done or cancel on a task that is not open; reopen on an open task, or while another open task holds its `dedup_key` |
