"""Home: three numbers, the available-tasks list, and one button (Start or Continue task)."""


import pytest
from fastapi.testclient import TestClient

import auth
import board
import home
import llm
import main
from models import Task

SAM = {"name": "Sam Example", "email": "sam@example.edu", "role": "member"}


@pytest.fixture(autouse=True)
def model_is_off_limits(monkeypatch):
    """Home must never call the model: any attempt fails the test."""

    def refuse(*args, **kwargs):
        raise AssertionError("Home called the model")

    monkeypatch.setattr(llm, "get_client", refuse)
    monkeypatch.setattr(llm, "CoachStream", refuse)


@pytest.fixture
def client():
    main.app.dependency_overrides[auth.require_user] = lambda: SAM
    main.app.dependency_overrides[auth.optional_user] = lambda: SAM
    # Home reads the session itself, so give it a real signed-in cookie too.
    with TestClient(main.app) as c:
        yield c
    main.app.dependency_overrides.clear()


@pytest.fixture
def signed_in(monkeypatch, client):
    monkeypatch.setattr(auth, "session_user", lambda request: SAM)
    monkeypatch.setattr(home.auth, "session_user", lambda request: SAM)
    return client


def add(session, code, title="Task", subsystem="Enclosure", status="todo", owner=None, **kw):
    task = Task(
        code=code,
        title=title,
        subsystem=subsystem,
        task_type=kw.pop("task_type", "Design"),
        stage=kw.pop("stage", "CAD"),
        status=status,
        owner=owner,
    )
    session.add(task)
    session.commit()
    return task


def test_signed_out_visitors_see_a_preview_with_blurred_tasks_they_cannot_open(session):
    add(session, "E01", "Secret enclosure bracket", status="todo", owner="Alex Example")
    add(session, "E02", "Another real title", status="todo")
    add(session, "E03", "A third real title", status="in_progress", owner="Alex Example")

    with TestClient(main.app) as anonymous:
        response = anonymous.get("/")
    html = response.text

    assert response.status_code == 200
    assert 'href="/login">Sign in with Google</a>' in html
    assert '<nav class="sidebar__nav" aria-label="Main">' in html
    assert 'href="/build"' in html  # the nav a visitor sees has the Build tab too
    assert "You’re looking at a preview" in html
    assert "The task count is real" in html and "build progress is real" not in html
    # The count is real; real titles, owners and links to tasks are not in the page.
    assert '<span class="tile__n">1</span>' in html  # E02 is the only available task
    assert "Secret enclosure bracket" not in html
    assert "Another real title" not in html and "A third real title" not in html
    assert "Alex Example" not in html
    assert 'href="/tasks/E01"' not in html and 'href="/tasks/E02"' not in html
    assert 'class="is-blurred"' in html
    # No button in the page: nothing to claim, start or continue.
    page = html[html.index('<div class="tiles"') : html.index("</main>")]
    assert "<button" not in page and "<form" not in page
    assert "Start task" not in html and "Continue task" not in html


def test_the_preview_leaks_no_task_text_or_task_links_from_the_tracker(session):
    for i in range(8):
        add(session, f"M0{i}", f"Leak canary {i}", status="todo", owner=None)
    add(session, "M09", "Owned canary", status="in_progress", owner="Casey Canary")
    session.commit()

    with TestClient(main.app) as anonymous:
        html = anonymous.get("/").text

    assert "canary" not in html.lower()
    assert "Casey" not in html
    assert not [part for part in html.split('href="') if part.startswith("/tasks/")]
    assert html.count("home-row__title") == 6  # LIST_LIMIT stand-ins, made up on the server


def test_home_is_three_numbers_a_list_and_one_button_and_nothing_else(session, signed_in):
    add(session, "E01", "Map out electrical enclosure", status="in_progress", owner="Sam Example")
    add(session, "M01", "Free one")

    html = signed_in.get("/").text
    main_html = html[html.index('<div class="tiles"') : html.index("</main>")]  # the page, not the shell

    assert main_html.count('<span class="tile__n">') == 3
    assert main_html.count("<button") == 0 and "<form" not in main_html
    for gone in (
        "Vehicle overview", "gauge", "crush.png", "Next step", "coach", "Active task",
        "Move to next stage", "Claim", "Log today", "Open task", "Open build map",
    ):
        assert gone not in main_html, gone
    # the only link styled as a button is the one button
    assert main_html.count('class="btn') == 1


def test_the_button_is_continue_task_when_the_member_has_one_in_progress(session, signed_in):
    add(session, "E01", "Map out electrical enclosure", status="in_progress", owner="Sam Example")
    add(session, "M01", "Free one")

    html = signed_in.get("/").text

    assert '<a class="btn btn--primary btn--large" href="/tasks/E01">Continue task' in html
    assert "Start task" not in html


def test_the_button_is_start_task_for_the_top_available_task_when_none_is_in_progress(session, signed_in):
    add(session, "M02", "Second free")
    add(session, "M01", "First free")
    add(session, "E09", "Someone else's", status="in_progress", owner="Alex Example")

    html = signed_in.get("/").text

    assert '<a class="btn btn--primary btn--large" href="/tasks/M01">Start task' in html
    assert "Continue task" not in html


def test_the_button_starts_the_members_own_unstarted_task_before_an_unclaimed_one(session, signed_in):
    add(session, "A01", "Free one")
    add(session, "E02", "Assigned to me", status="todo", owner="Sam Example")

    html = signed_in.get("/").text

    assert 'href="/tasks/E02">Start task' in html
    assert 'href="/tasks/A01">Start task' not in html and "Continue task" not in html


def test_a_task_in_progress_beats_an_unstarted_one(session, signed_in):
    add(session, "E01", status="todo", owner="Sam Example")
    add(session, "E02", status="in_progress", owner="Sam Example")

    assert 'href="/tasks/E02">Continue task' in signed_in.get("/").text


def test_a_task_on_a_review_stage_counts_as_in_progress_when_nothing_else_is(session, signed_in):
    add(session, "E01", "In review one", status="needs_review", owner="Sam Example", stage="Lead review")
    add(session, "M01", "Free one")

    assert 'href="/tasks/E01">Continue task' in signed_in.get("/").text


def test_with_nothing_to_start_there_is_no_button(session, signed_in):
    add(session, "M01", owner="Alex Example", status="in_progress")

    html = signed_in.get("/").text

    assert "Every task has an owner." in html
    assert "Start task" not in html and "Continue task" not in html


def test_the_list_has_at_most_six_available_tasks_linking_to_their_pages(session, signed_in):
    for i in range(8):
        add(session, f"M0{i}", f"Free {i}")
    add(session, "M09", "Owned", owner="Alex Example")

    html = signed_in.get("/").text

    assert html.count('class="home-row__title"') == 6
    assert 'href="/tasks/M00">Free 0' in html
    assert "View all 8 →" in html
    assert "Owned" not in html.split('id="available"')[1]


def test_the_page_title_is_home_and_has_no_tagline_lines(session, signed_in):
    html = signed_in.get("/").text

    assert "One build. Clear next moves." not in html
    assert "One team. Every system moving." not in html
    assert '<h1 class="page-title">Home</h1>' in html and "Build control" not in html


def test_the_review_tile_counts_unanswered_notifications_not_review_stages(session, signed_in):
    import review

    review_stage = add(session, "E01", status="needs_review", owner="Sam Example", stage="Lead review")
    asked = add(session, "E02", status="in_progress", owner="Sam Example")
    add(session, "E03", status="needs_review", owner="Alex Example", stage="Lead review")
    review.notify(session, asked, SAM, "")

    html = signed_in.get("/").text
    tile = html[html.index("Your tasks in review") - 120 : html.index("Your tasks in review") + 120]

    assert '<span class="tile__n">1</span>' in tile
    assert "Waiting for a lead to see" in tile and "Waiting for leads to check" not in html
    assert review_stage.status == "needs_review"  # sitting on a review stage adds nothing


def test_the_page_says_plainly_when_the_database_fails(monkeypatch, signed_in):
    def boom(session):
        raise RuntimeError("postgresql://user:secret@host/db is down")

    monkeypatch.setattr(board, "load_tasks", boom)

    response = signed_in.get("/")

    assert response.status_code == 503
    assert "Couldn&#39;t load tasks from the database right now." in response.text
    assert "secret" not in response.text
    assert "Available tasks" in response.text  # the rest of the page still renders
