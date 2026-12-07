"""The Today | Earlier toggle on the Notebook: Today's entry <-> the earlier records, staying on
the same tab, and the Crush Doc button at the top. Made-up people and tasks; Google is a fake."""

import re
from datetime import timedelta
from html import unescape
from pathlib import Path

from fake_crush_doc import DOC_ID
from fake_google import http_error
from fastapi.testclient import TestClient
from notebook_helpers import HTMX, MEMBER, OTHER, add_note, add_task, stored

import main
import notebook
from models import DriveWrite, WorkNote, utc_now

STATIC = Path(__file__).resolve().parents[1] / "static"
EARLIER = "/notebook/swap/earlier"
LATEST = "/notebook/swap/latest"


def tabs(html):
    """The toggle's two tabs: {value: (aria-selected, label)}."""
    found = {}
    for attrs, label in re.findall(r'<button ([^>]*role="tab"[^>]*)>(.*?)</button>', html, re.DOTALL):
        value = re.search(r'value="(\w+)"', attrs).group(1)
        selected = re.search(r'aria-selected="(\w+)"', attrs).group(1)
        found[value] = (selected, " ".join(unescape(re.sub(r"<[^>]+>", "", label)).split()))  # &nbsp; reads as a space
    return found


def test_the_toggle_is_a_tablist_in_the_panel_and_on_the_page(session, as_user):
    add_task(session)
    client = as_user(MEMBER)

    panel = client.get("/notebook/panel?tab=today", headers=HTMX).text
    page = client.get("/notebook").text

    for html, where in ((panel, "panel"), (page, "page")):
        assert html.count('role="tablist"') == 1
        assert tabs(html) == {"today": ("true", "Today"), "earlier": ("false", "Earlier")}
        assert f'hx-get="/notebook/swap/earlier?enter=1&in={where}"' in unescape(html)
        assert f'hx-get="/notebook/swap/latest?in={where}"' in unescape(html)
        # Each tab names its panel, and the panel is named by its tab.
        for tab, controls in (("today", "nb-today"), ("earlier", "nb-swap")):
            assert f'aria-controls="{controls}"' in html
            assert f'id="{controls}" role="tabpanel" aria-labelledby="nb-tab-{tab}"' in html
        assert 'id="nb-did"' in html


def test_on_the_page_the_toggle_sits_in_the_card_header_before_private_notes(session, as_user):
    html = as_user(MEMBER).get("/notebook").text

    head = html[html.index('class="panel__head nbcard__head"') : html.index('class="nbswap"')]
    assert head.index('role="tablist"') < head.index('href="/notebook?tab=private"')


def test_earlier_counts_the_members_own_entries_and_hides_zero(session, as_user):
    task = add_task(session)
    add_note(session, task, member=OTHER, did="Someone else's words.", state="published")
    client = as_user(MEMBER)
    assert tabs(client.get("/notebook").text)["earlier"][1] == "Earlier"

    add_note(session, task, did="Cut the side panels.", state="published")
    add_note(session, task, did="Half written.", state="draft")

    for url in ("/notebook", "/notebook/panel?tab=today", "/notebook?tab=earlier"):
        html = client.get(url, headers=HTMX if "panel" in url else {}).text
        assert tabs(html)["earlier"][1] == "Earlier (2)", url
        assert '&nbsp;<span class="nbtoggle__n">(2)</span>' in html


def test_a_failed_count_only_loses_the_number(session, as_user, monkeypatch):
    add_note(session, add_task(session), did="Cut the side panels.", state="published")

    def broken(*args, **kwargs):
        raise RuntimeError("down")

    monkeypatch.setattr(notebook, "entry_count", broken)

    response = as_user(MEMBER).get("/notebook")

    assert response.status_code == 200 and 'id="nb-did"' in response.text
    assert tabs(response.text)["earlier"][1] == "Earlier"


def test_the_other_tabs_have_no_toggle(session, as_user):
    client = as_user(MEMBER)

    for url in ("/notebook/panel?tab=earlier", "/notebook/panel?tab=private", "/notebook?tab=private"):
        html = client.get(url, headers=HTMX if "panel" in url else {}).text
        assert "nbswap" not in html and "nbtoggle" not in html, url


def test_earlier_returns_only_the_records(session, as_user):
    task = add_task(session)
    add_note(session, task, did="Cut the side panels.", state="published")
    add_note(session, task, member=OTHER, did="Someone else's words.", state="published")

    response = as_user(MEMBER).get(f"{EARLIER}?in=panel&enter=1&tab=earlier", headers=HTMX)

    html = response.text
    assert response.status_code == 200
    assert "Cut the side panels." in html and "Someone else" not in html
    assert "data-nbswap-view" in html and "data-enter" in html
    # A fragment for #nb-swap: no page, no tabs, no toggle, no second copy of the entry form.
    assert "<html" not in html and "sidepanel__tabs" not in html
    assert 'role="tab"' not in html and 'id="nb-did"' not in html


def test_today_returns_nothing_to_show(session, as_user):
    add_task(session)

    response = as_user(MEMBER).get(f"{LATEST}?in=page&tab=today", headers=HTMX)

    assert response.status_code == 200
    assert response.text.strip() == "<span data-returned hidden></span>"


def test_filter_more_and_edit_stay_in_the_view(session, as_user):
    task = add_task(session)
    for n in range(notebook.PAGE_SIZE + 1):
        add_note(session, task, did=f"Entry {n}.", state="published", when=utc_now() - timedelta(minutes=n))
    add_note(session, task, did="Half written.", state="draft")
    client = as_user(MEMBER)

    panel = unescape(client.get(f"{EARLIER}?in=panel&filter=M06", headers=HTMX).text)
    page = unescape(client.get(f"{EARLIER}?in=page", headers=HTMX).text)

    assert 'hx-get="/notebook/swap/earlier?in=panel" hx-target="#nb-swap"' in panel  # the filter
    assert "/notebook/swap/earlier?in=panel&filter=M06&page=2" in panel
    assert 'hx-get="/notebook/panel?tab=today&entry=' in panel  # Edit draft opens Today's entry
    assert "/notebook/swap/earlier?in=page&page=2" in page
    assert 'href="/notebook?tab=today&entry=' in page and "hx-get=\"/notebook/panel" not in page
    more = client.get(f"{EARLIER}?in=panel&page=2", headers=HTMX).text
    assert f"Entry {notebook.PAGE_SIZE}." in more and "data-enter" not in more  # no re-slide


def test_without_javascript_the_toggle_submits_to_the_page(session, as_user):
    task = add_task(session)
    add_note(session, task, did="Cut the side panels.", state="published")
    client = as_user(MEMBER)

    page = client.get("/notebook?tab=earlier").text
    by_hand = client.get(f"{EARLIER}?filter=M06", follow_redirects=False)
    back_by_hand = client.get(LATEST, follow_redirects=False)

    assert tabs(page)["earlier"][0] == "true" and tabs(page)["today"][0] == "false"
    assert "Cut the side panels." in page and 'id="nb-did"' in page
    assert '<form class="nbtoggle" method="get" action="/notebook">' in page
    assert 'type="submit" name="tab" value="today"' in page and "tabindex=\"-1\" role" not in page
    assert by_hand.status_code == 303
    assert by_hand.headers["location"] == "/notebook?tab=earlier&filter=M06"
    assert back_by_hand.status_code == 303 and back_by_hand.headers["location"] == "/notebook"


def test_signed_out_visitors_are_sent_to_sign_in(session):
    add_note(session, add_task(session), did="Cut the side panels.", state="published")
    with TestClient(main.app) as client:
        for url in (EARLIER, LATEST):
            response = client.get(url, headers=HTMX, follow_redirects=False)
            assert response.status_code == 303 and response.headers["location"].startswith("/login")
            assert "Cut the side panels." not in response.text


def test_a_database_failure_is_said_in_the_view(session, as_user, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("down")

    monkeypatch.setattr(notebook, "earlier_entries", broken)

    response = as_user(MEMBER).get(f"{EARLIER}?in=panel", headers=HTMX)

    assert response.status_code == 200
    assert "Couldn&#39;t load this from the database" in response.text and "data-nbswap-view" in response.text


def test_retry_among_the_records_answers_with_them_again(session, as_user, doc):
    add_task(session)
    doc.fail_get = http_error(503, "unavailable")
    client = as_user(MEMBER)
    client.post("/notebook/entry/publish", data={"task": "M06", "did": "Tack-welded."}, headers=HTMX)
    (note,) = stored(session, WorkNote)
    listed = unescape(client.get(f"{EARLIER}?in=panel", headers=HTMX).text)
    assert f'hx-post="/notebook/entries/{note.id}/retry?view=swap&in=panel&page=1"' in listed
    doc.fail_get = None

    response = client.post(f"/notebook/entries/{note.id}/retry?view=swap&in=panel&page=1", headers=HTMX)

    assert "Published. Written to the Enclosure tab" in response.text
    assert "data-nbswap-view" in response.text and "sidepanel__tabs" not in response.text  # no tab change
    assert stored(session, DriveWrite)[0].status == "written"


def test_a_refused_retry_among_the_records_keeps_the_view(session, as_user):
    response = as_user(MEMBER).post("/notebook/entries/999/retry?view=swap&in=page", headers=HTMX)

    assert response.status_code == 404
    assert "isn&#39;t in your notebook" in response.text and "data-nbswap-view" in response.text


# --- the Crush Doc button ------------------------------------------------------------------


def test_the_crush_doc_button_is_on_the_page_and_in_the_panel(session, as_user, monkeypatch):
    monkeypatch.setenv("DECISIONS_DOC_ID", DOC_ID)
    client = as_user(MEMBER)

    page = client.get("/notebook").text
    other = client.get("/tasks").text  # the side panel's bar, in every page's shell

    link = f'<a class="btn btn--primary crush-doc" href="https://docs.google.com/document/d/{DOC_ID}/edit" target="_blank" rel="noopener noreferrer">Crush Doc'
    assert page.count(link) == 1 and other.count(link) == 1
    assert other.index('id="notebook-title"') < other.index(link) < other.index('id="notebook-body"')


def test_with_no_document_set_up_there_is_no_button(session, as_user, monkeypatch):
    monkeypatch.delenv("DECISIONS_DOC_ID", raising=False)
    client = as_user(MEMBER)

    for url in ("/notebook", "/tasks"):
        html = client.get(url).text
        assert "Crush Doc<" not in html and "crush-doc" not in html


# --- the stylesheet --------------------------------------------------------------------------


def test_the_slide_is_css_only_and_off_for_reduced_motion():
    css = (STATIC / "styles" / "extras.css").read_text()

    assert "@keyframes nbswap-from-right" in css and "@keyframes nbswap-from-left" in css
    assert (
        "@media (prefers-reduced-motion: reduce) { .nbswap__view[data-enter], "
        ".nbswap__other:has([data-returned]) + .nbswap__latest { animation: none; } }"
    ) in css
