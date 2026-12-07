"""Home (`/`): what should I do next?

Top to bottom, and nothing else: three numbers (notes this week, your tasks a lead hasn't
seen yet, available tasks), the available tasks as a full-width list, and ONE button that
opens a task page: "Continue task" (the member's task in progress) or "Start task" (their own
unstarted task, else the top available one). Build progress (the render, the gauge, a bar per part) is the Build tab
(`build_progress.py`). Signed-out visitors see the same page as a read-only preview: the available
count is real, the tasks are made-up stand-ins (`board.preview_tasks`), nothing opens.
"""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlmodel import Session

import auth
import board
import db
import notebook
import progress
import review
import shell
from models import Task

log = logging.getLogger("crush_coach")
templates = shell.templates()
router = APIRouter()

LIST_LIMIT = 6


def my_task(tasks: list[Task], user: auth.User) -> Task | None:
    """The member's task for the button: in progress, else on a review stage, else not started."""
    mine = [t for t in tasks if progress.owned_by(t, user["name"], user["email"])]
    for status in ("in_progress", "needs_review", "todo"):
        for task in mine:
            if task.status == status:
                return task
    return None


@router.get("/", response_class=HTMLResponse)
def home(
    request: Request,
    session: Annotated[Session, Depends(db.get_session)],
):
    return render_home(request, session, auth.session_user(request))


def render_home(
    request: Request,
    session: Session,
    user: auth.User | None,
    *,
    notice: str | None = None,
    status: int | None = None,
) -> HTMLResponse:
    """The Home page. `notice` says what went wrong with a task move posted with `next=/`
    (the rest of the page still shows)."""
    preview = user is None

    error = None
    tasks: list[Task] = []
    try:
        tasks = board.load_tasks(session)
    except Exception as exc:  # noqa: BLE001  (a DB failure must not break the page)
        log.error("Could not load tasks (%s)", type(exc).__name__)
        error = "Couldn't load tasks from the database right now. Try again in a moment."

    current = None if preview else my_task(tasks, user)

    in_review = 0  # tasks of the member's that a lead has been notified about and not answered
    if not preview:
        try:
            waiting = review.waiting_task_ids(session)
            in_review = sum(
                1
                for t in tasks
                if t.id in waiting and progress.owned_by(t, user["name"], user["email"])
            )
        except Exception as exc:  # noqa: BLE001  (the tile shows 0; the rest still works)
            session.rollback()
            log.error("Could not count the notifications (%s)", type(exc).__name__)

    notes_week: int | None = None
    my_drafts = 0
    if not preview:
        try:
            notes_week, my_drafts = notebook.week_counts(session, user)
        except Exception as exc:  # noqa: BLE001  (the tile shows a dash; the rest still works)
            session.rollback()
            log.error("Could not count this week's notes (%s)", type(exc).__name__)

    unclaimed = [t for t in tasks if progress.is_unclaimed(t)]
    # The one button: the member's own task, else the top available task.
    action = None
    if not preview:
        if current is not None:
            label = "Start task" if current.status == "todo" else "Continue task"
            action = (label, current.code)
        elif unclaimed:
            action = ("Start task", unclaimed[0].code)
    listed = unclaimed[:LIST_LIMIT]
    context = {
        "user": user,
        "error": error,
        "notice": notice,
        "action": action,
        "tasks": board.preview_tasks(listed) if preview else listed,
        "preview": preview,
        "unclaimed_count": len(unclaimed),
        "notes_week": notes_week,
        "my_drafts": my_drafts,
        "in_review": in_review,
    }
    if status is None:
        status = 503 if error else 200
    return templates.TemplateResponse(request, "home.html", context, status_code=status)
