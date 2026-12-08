# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

from django.db import models


class Kind(models.TextChoices):
    MAIL = "mail", "Mail"
    PHONE = "phone", "Phone"
    LINKEDIN = "linkedin", "LinkedIn"
    MEETING = "meeting", "Meeting"
    TODO = "todo", "To do"


class Status(models.TextChoices):
    OPEN = "open", "Open"
    DONE = "done", "Done"
    CANCELLED = "cancelled", "Cancelled"


class CallResult(models.TextChoices):
    """What came of a phone task; empty on every other kind and on phone tasks closed before 0.2.0."""

    NOT_ANSWERED = "not_answered", "Not answered"
    ANSWERED = "answered", "Answered"
    CALL_BACK = "call_back", "Call back"
    WRONG_NUMBER = "wrong_number", "Wrong number"
    NOT_INTERESTED = "not_interested", "Not interested"
    MEETING_BOOKED = "meeting_booked", "Meeting booked"


class Due(models.TextChoices):
    """Buckets of `due_at` on the caller's local day."""

    OVERDUE = "overdue", "Overdue"
    TODAY = "today", "Today"
    UPCOMING = "upcoming", "Upcoming"
    NONE = "none", "No deadline"
