# Changelog

## 0.2.0 — 2026-12-12

### Added

- Call result: `Task.result` (`CallResult`: `not_answered`, `answered`, `call_back`, `wrong_number`, `not_interested`,
  `meeting_booked`) and `Task.follows` (migration `0002_call_result`; existing rows: empty, null). `POST
  tasks/<id>/done/` takes `result`, `contact_ref` and `next_attempt_at` besides `outcome`; `POST tasks/` takes `done`
  to create a task already done (a logged call, one request). `next_attempt_at` opens the next phone task "Call again"
  for the owner. `task_service.close()` takes `result` and `contact_ref`, both optional. `task_closed` carries
  `result`.
- `report_service.phone_results_per_person_day(channel_idx, span, zone)`: done phone tasks with a result per `done_by`
  and local day.
- `describe_refs` signal (synchronous, `channel_idx`, `refs`): owning modules describe references. List, today and
  task responses carry `contact_name` and `contact_phone` and fill an empty `subject_label` (one round per page).
- `POST tasks/` without `subject_label` takes the label from the reference; a reference its module refuses (missing in
  the channel, malformed) is a 400 on `subject_ref` / `contact_ref`; refs no module answers for stay accepted.
- Assignment notice: a task created for, re-assigned to, or opened as the next attempt for another person gives that
  person one bell-only notification (kind, subject label, due day; never the free text), on commit; a failure is
  logged, never undoes the task.

### Changed

- **A phone task closed through the API needs a `result`**: `POST tasks/<id>/done/` without one answers 400. Tasks of
  the other kinds close as before.

### Upgrade

- `manage.py migrate` (`0002_call_result`). A client that closes phone tasks sends `result` from now on; the CMS does
  from 3.11.0.

## 0.1.0 — 2026-11-29

First release. Tasks for people: any module gives a person something to do by a date, about any object.

- `Task` (`channel_idx`, opaque `subject_ref` / `contact_ref`, `subject_label`, kind `mail | phone | linkedin |
  meeting | todo`, `due_at`, `owner`, status `open | done | cancelled`, outcome, `dedup_key`, `reminded_at`).
- `task_service`: `create` (idempotent through `dedup_key` among open tasks), `update` (field whitelist), `close`,
  `cancel`, `reopen`, `list_tasks` (owner, status, due bucket on the caller's local day, subject, kind), `today`,
  `scrub`. Signals `task_created`, `task_closed`, `task_reopened`, on commit.
- Beat `django_todo.remind_due` (queue `todo_default`): one personal, bell-only notification per due task through
  `entirius-django-notifications` 0.3.0 (soft dependency).
- Admin API v2 under `api/todo/v2/admin/<channel_idx>/`: `tasks/` (list, create), `tasks/<id>/` (get, patch),
  `done/`, `cancel/`, `reopen/`, `today/`. Access area `todo.tasks`.
- `django_todo.__version__ = "0.1.0"` (munin reports it); a test keeps it equal to `pyproject.toml`.
- GDPR hooks with empty results: the module holds references, not addresses.
