"""The task page's layout: the coach is open, everything else is a closed <details>
(docs/design.md, Folded sections). Made-up task and people."""

import re

import pytest
from notebook_helpers import HTMX, LEAD, MEMBER, add_task

import taskpage

SECTIONS = ["Progress", "About this task", "History"]
LEAD_SECTIONS = ["Progress", "Type and steps", "About this task", "History"]
FOLD = re.compile(
    r'<section class="panel fold" aria-labelledby="([\w-]+)">.*?<details([^>]*)>\s*'
    r'<summary><h2 class="panel__title" id="\1">([^<]+)</h2></summary>',
    re.DOTALL,
)


def folds(html):
    """[(title, is open)] for each folded section, in page order."""
    return [(title, "open" in attrs.split()) for _, attrs, title in FOLD.findall(html)]


@pytest.mark.parametrize(("user", "titles"), [(MEMBER, SECTIONS), (LEAD, LEAD_SECTIONS)])
def test_every_section_but_the_coach_starts_closed(session, as_user, user, titles):
    add_task(session)

    html = as_user(user).get("/tasks/M06").text

    assert folds(html) == [(title, False) for title in titles]
    # Nothing groups them: a shared `name` would close one when another opens.
    assert not re.search(r"<details[^>]*\sname=", html)
    coach = html.split('id="coach"')[1].split("</section>")[0]
    assert "<details" not in coach and 'id="coach-message"' in coach


def test_the_stage_buttons_and_status_are_inside_progress(session, as_user):
    add_task(session)

    html = as_user(MEMBER).get("/tasks/M06").text

    progress = html.split('id="progress-heading"')[1].split("</details>")[0]
    assert "In progress" in progress and 'name="action" value="advance"' in progress


@pytest.mark.parametrize("op", ["add", "save"])
def test_type_and_steps_stays_open_when_the_editor_comes_back_unsaved(session, as_user, op):
    add_task(session)
    # "add" rearranges without saving; saving a blank name is refused.
    data = {"op": op, "orig": [""], "name": ["" if op == "save" else "Drawing"]}

    response = as_user(LEAD).post("/tasks/M06/steps", data=data)

    assert dict(folds(response.text)) == {t: t == "Type and steps" for t in LEAD_SECTIONS}


def test_a_history_that_cannot_load_is_shown_open(session, as_user, monkeypatch):
    add_task(session)

    def broken(*args, **kwargs):
        raise RuntimeError("no database")

    monkeypatch.setattr(taskpage, "history", broken)
    html = as_user(MEMBER).get("/tasks/M06").text

    assert dict(folds(html)) == {t: t == "History" for t in SECTIONS}


def test_the_removed_tidy_route_is_gone(session, as_user):
    add_task(session)
    client = as_user(MEMBER)

    response = client.post("/notebook/entry/tidy", data={"task": "M06", "did": "x"}, headers=HTMX)

    assert response.status_code == 404
    assert "Tidy" not in client.get("/notebook/panel").text
