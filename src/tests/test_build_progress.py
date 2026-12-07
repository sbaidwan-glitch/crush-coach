"""Build (`/build`): the render, the gauge and a bar per part, all from the tasks' statuses."""

import pytest
from fastapi.testclient import TestClient

import auth
import board
import llm
import main
from models import Task

SAM = {"name": "Sam Example", "email": "sam@example.edu", "role": "member"}


@pytest.fixture(autouse=True)
def model_is_off_limits(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("Build called the model")

    monkeypatch.setattr(llm, "get_client", refuse)
    monkeypatch.setattr(llm, "CoachStream", refuse)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(auth, "session_user", lambda request: SAM)  # Build reads the session itself
    main.app.dependency_overrides[auth.require_user] = lambda: SAM
    main.app.dependency_overrides[auth.optional_user] = lambda: SAM
    with TestClient(main.app) as c:
        yield c
    main.app.dependency_overrides.clear()


def add(session, code, title="Task", subsystem="Enclosure", status="todo", owner=None):
    session.add(
        Task(code=code, title=title, subsystem=subsystem, task_type="Design", stage="CAD", status=status, owner=owner)
    )
    session.commit()


def test_build_progress_comes_from_statuses(session, client):
    add(session, "M01", status="done")
    add(session, "M02", status="in_progress", owner="A")
    add(session, "M03", subsystem="Thrusters")
    add(session, "M04", subsystem="Thrusters", status="needs_review", owner="B")

    html = client.get("/build").text

    assert "1 of 4 tasks done" in html and "Build complete" in html
    assert 'aria-label="Build 25 percent complete"' in html
    # the gauge arc is the unfilled part of a circle of circumference 439.8: 75% of it
    assert "--off:329.9" in html
    assert 'aria-label="Enclosure: 1 of 2 done, 1 in progress"' in html
    assert 'aria-label="Thrusters: 0 of 2 done, 1 in progress"' in html
    assert 'href="/tasks?show=all#thrusters"' in html
    assert "width:50.0%" in html  # Enclosure: 1 of 2 done
    assert "width:0.0%" in html  # Thrusters: none done
    assert 'href="/tasks?show=all">Open build map' in html


def test_an_empty_build_is_zero_percent_not_made_up(session, client):
    html = client.get("/build").text

    assert 'aria-label="Build 0 percent complete"' in html and "--off:439.8" in html
    assert "0 of 0 tasks done" in html


def test_crush_render_has_a_tag_per_part_linking_to_its_tasks(session, client):
    add(session, "M01", status="done")
    add(session, "M02", subsystem="Gripper", status="in_progress", owner="A")
    add(session, "M03", subsystem="Torpedo")

    html = client.get("/build").text

    assert '<img src="/static/img/crush.png" alt="CAD render of Crush">' in html
    assert 'href="/tasks?show=all#enclosure" style="left:54%;top:31%"' in html
    for slug in ("seals", "thrusters", "actuators"):
        assert f'class="render__tag" href="/tasks?show=all#{slug}"' in html
    assert "Actuators 0/2" in html and "Enclosure 1/1" in html
    # a mark and words in each tag: all done / started / not started
    assert "Done: " in html and "Started: " in html and "Not started: " in html


def test_signed_out_visitors_see_real_progress_and_no_task_text(session):
    add(session, "E01", "Secret enclosure bracket", status="done", owner="Alex Example")
    add(session, "E02", "Another real title", status="todo")

    with TestClient(main.app) as anonymous:
        response = anonymous.get("/build")
    html = response.text

    assert response.status_code == 200
    assert "1 of 2 tasks done" in html and 'aria-label="Build 50 percent complete"' in html
    assert "Secret enclosure bracket" not in html and "Another real title" not in html
    assert "Alex Example" not in html
    assert 'href="/login">Sign in with Google</a>' in html


def test_a_signed_in_member_sees_sign_out_not_sign_in(session, client):
    html = client.get("/build").text

    assert 'href="/logout"' in html and 'href="/login"' not in html


def test_the_build_tab_is_in_the_nav_and_marked_current(session, client):
    html = client.get("/build").text

    assert 'href="/build" aria-current="page"' in html
    assert 'href="/" aria-current="page"' not in html
    assert '<h1 class="page-title">Build</h1>' in html


def test_the_page_says_plainly_when_the_database_fails(monkeypatch, client):
    def boom(session):
        raise RuntimeError("postgresql://user:secret@host/db is down")

    monkeypatch.setattr(board, "load_tasks", boom)

    response = client.get("/build")

    assert response.status_code == 503
    assert "Couldn&#39;t load tasks from the database right now." in response.text
    assert "secret" not in response.text
    assert "Vehicle overview" in response.text  # the rest of the page still renders
