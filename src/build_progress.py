"""Build (`/build`): how far along Crush is.

The render of Crush with a tag per part, the progress gauge and a bar per part. Every number
comes from the tasks' statuses through `progress.py` (nothing is made up), and the model is
never called. The page holds no task titles or names, so signed-out visitors see it too.
"""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlmodel import Session

import auth
import board
import db
import progress
import shell

log = logging.getLogger("crush_coach")
templates = shell.templates()
router = APIRouter()


@router.get("/build", response_class=HTMLResponse)
def build(request: Request, session: Annotated[Session, Depends(db.get_session)]):
    user = auth.session_user(request)
    error = None
    tasks = []
    try:
        tasks = board.load_tasks(session)
    except Exception as exc:  # noqa: BLE001  (a DB failure must not break the page)
        log.error("Could not load tasks (%s)", type(exc).__name__)
        error = "Couldn't load tasks from the database right now. Try again in a moment."
    groups = progress.group_progress(tasks)
    context = {"user": user, "error": error, "groups": groups, "total": progress.overall(groups)}
    return templates.TemplateResponse(
        request, "build.html", context, status_code=503 if error else 200
    )
