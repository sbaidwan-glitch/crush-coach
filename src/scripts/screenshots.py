"""Screenshot the main pages at phone and desktop width: `make screenshots`.

    cd src && ../.venv/bin/python scripts/screenshots.py

Starts the app against a throwaway SQLite database seeded with the made-up sample
tasks, signs in with a forged session cookie for a made-up member, and saves
/, /tasks, /tasks/E01 (a member's own task in progress), /tasks/G01 (a lead was notified),
/tasks/G01 as a member (a conflicting coach answer with "Ask a lead to settle this"), /tasks/M02 (a "Plan my next steps" answer), the Notebook (page and side panel), the lead Inbox (one card of each kind), the Record, the Timeline and /profile, /admin and /admin/import at 375px and 1280px into
.context/screenshots/ (gitignored).
It never touches your real database, your .env secrets, the model or Google.

One-time setup: `.venv/bin/pip install -r requirements-dev.txt`
and `.venv/bin/playwright install chromium`.
"""

import argparse
import base64
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import timedelta
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
ROOT = SRC.parent
OUT = ROOT / ".context" / "screenshots"
WIDTHS = (375, 1280)
# The theme follows the browser's colour scheme: light files keep their names, dark ones get "-dark".
SCHEMES = ("light", "dark")
# (file name, path, who is signed in)
PAGES = (
    ("home", "/", "member"),
    ("home-lead", "/", "lead"),
    ("build", "/build", "member"),
    ("tasks", "/tasks", "lead"),
    ("tasks-member", "/tasks", "member"),  # lands on Mine
    ("tasks-member-all", "/tasks?show=all", "member"),  # "Yours" marks, and Your suggestions
    ("timeline", "/timeline", "member"),
    ("timeline-lead", "/timeline", "lead"),
    ("profile", "/profile", "member"),
    ("task-E01", "/tasks/E01", "member"),
    ("task-G01-lead", "/tasks/G01", "lead"),
    ("task-M04", "/tasks/M04", "member"),
    ("task-G01-member", "/tasks/G01", "member"),
    ("inbox", "/inbox", "lead"),
    ("inbox-edit", "/inbox?edit=1", "lead"),
    ("record", "/record", "member"),
    ("record-seals", "/record?part=seals", "member"),
    ("record-empty", "/record?part=thrusters", "member"),
    ("record-notes", "/record?notes=1", "member"),
    ("record-notes-lead", "/record?notes=1", "lead"),
    # The Notebook as a page: compose on the left, history on the right (the side panel shows
    # the same content; see DRAWERS). E01 has a draft with photos and suggested specs.
    ("notebook", "/notebook?task=E01", "member"),
    ("notebook-blank", "/notebook?task=M04", "member"),
    ("notebook-earlier", "/notebook?tab=earlier", "member"),  # after the arrow
    ("notebook-private", "/notebook?tab=private", "member"),
    ("notebook-lead", "/notebook", "lead"),
    ("task-plan", "/tasks/M02", "member"),
    ("admin", "/admin", "lead"),
    ("admin-import", "/admin/import", "lead"),
    # Signed out: a read-only preview (the task and decision pages are a sign-in prompt, 401)
    ("home-guest", "/", "guest"),
    ("tasks-guest", "/tasks", "guest"),
    ("timeline-guest", "/timeline", "guest"),
    ("task-guest", "/tasks/E01", "guest"),
    ("record-guest", "/record", "guest"),
)
EXPECTED_STATUS = {"task-guest": 401, "record-guest": 401, "timeline-guest": 401}
# Pages where the Notebook button is pressed, and the panel (a drawer) is photographed open, on
# its Today's entry tab and then on Earlier and Private notes.
DRAWERS = (("drawer-task", "/tasks/E01"),)  # (Home has no Notebook button)
DRAWER_TABS = (("earlier", "Earlier"), ("private", "Private notes"))

# Made-up values; nothing here is a real secret, person or team data.
SESSION_SECRET = "screenshots-only-not-a-secret"
MEMBER = {"name": "Riley Sample", "email": "member@example.edu", "role": "member"}
LEAD = {"name": "Lee Sample", "email": "lead@example.edu", "role": "lead"}


def shown(path: Path) -> Path:
    """A path for the log: relative to the repo when it is inside it."""
    return path.relative_to(ROOT) if path.is_relative_to(ROOT) else path


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def session_cookie(user: dict[str, str]) -> str:
    """A Starlette session cookie: base64 JSON signed with the session secret."""
    from itsdangerous import TimestampSigner

    payload = base64.b64encode(json.dumps({"user": user}).encode("utf-8"))
    return TimestampSigner(SESSION_SECRET).sign(payload).decode("utf-8")


def sample_photo(number: int) -> tuple[bytes, int, int]:
    """A made-up photo: a gradient with a few shapes, as a JPEG."""
    import io

    from PIL import Image, ImageDraw

    width, height = 640, 480
    image = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(image)
    for y in range(height):
        shade = 70 + int(110 * y / height)
        draw.line([(0, y), (width, y)], fill=(shade, shade + 15 + number * 10, shade + 35))
    draw.rectangle([120 + number * 40, 140, 360 + number * 40, 340], outline=(240, 240, 240), width=6)
    draw.ellipse([420, 100 + number * 30, 540, 220 + number * 30], fill=(30, 50, 70))
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=80)
    return buffer.getvalue(), width, height


def seed() -> None:
    """Create the schema, import the sample tasks, add one made-up coach exchange."""
    sys.path.insert(0, str(SRC))
    from sqlmodel import Session, select

    import db
    import import_tasks
    from models import (
        AnswerRequest,
        CoachMessage,
        Decision,
        DecisionTask,
        DriveWrite,
        MemberProfile,
        NotePhoto,
        NoteSpec,
        PrivateNote,
        SyncState,
        Task,
        TaskEvent,
        TaskSuggestion,
        WorkNote,
        utc_now,
    )

    assert db.database_url().startswith("sqlite"), (
        "refusing to seed a non-SQLite database"
    )
    db.run_migrations()
    with Session(db.engine) as session:
        import_tasks.import_tasks(session, SRC / "sample_data" / "tasks.csv")
        task = session.exec(select(Task).where(Task.code == "M04")).one()
        # The signed-in member's own task, with a coach answer that ends in "Next step:".
        mine = session.exec(select(Task).where(Task.code == "E01")).one()
        mine.owner = MEMBER["name"]
        waiting = session.exec(select(Task).where(Task.code == "G01")).one()
        waiting.status = "needs_review"
        now = utc_now()
        session.add_all(
            [
                TaskEvent(
                    task_id=mine.id,
                    actor=MEMBER["name"],
                    from_status="todo",
                    to_status="in_progress",
                    created_at=now - timedelta(days=8),
                ),
                TaskEvent(
                    task_id=waiting.id,
                    actor=LEAD["name"],
                    from_status="needs_review",
                    to_status="in_progress",
                    kind="send_back",
                    note="Check the jaw spacing against the drawing.",
                    detail="Drawing",
                    created_at=now - timedelta(days=4),
                ),
                TaskEvent(
                    task_id=waiting.id,
                    actor="Jordan Demo",
                    from_status="in_progress",
                    to_status="needs_review",
                    kind="advance",
                    detail="Drawing",
                    created_at=now - timedelta(days=3),
                ),
                # The member notified a lead: this is the one card in the lead's Inbox.
                TaskEvent(
                    task_id=waiting.id,
                    actor="Jordan Demo",
                    from_status="needs_review",
                    to_status="needs_review",
                    kind="review_requested",
                    detail="Please confirm the jaw spacing.",
                    note='{"stage":"Lead review","entry":null}',
                    created_at=now - timedelta(days=2),
                ),
                CoachMessage(
                    task_id=mine.id,
                    member=MEMBER["email"],
                    role="user",
                    content="How do I start the tray layout?",
                ),
                CoachMessage(
                    task_id=mine.id,
                    member="coach",
                    role="assistant",
                    content=(
                        "Start from the current electronics tray sketch and check each "
                        "board against the component sheet. The decision below is "
                        "confirmed, so use it.\n\n"
                        "Next step: open the tray sub-assembly and check it against "
                        "the electrical component sheet."
                    ),
                    meta=json.dumps(
                        {
                            "sources": [
                                {
                                    "title": "Electrical component sheet (example)",
                                    "link": "https://docs.google.com/spreadsheets/d/example",
                                    "modified": "2026-10-20",
                                }
                            ],
                            "notes": [],
                        }
                    ),
                ),
            ]
        )
        planned = session.exec(select(Task).where(Task.code == "M02")).one()
        planned.owner = MEMBER["name"]
        planned.status = "in_progress"
        planned.stage = "Drawing"
        session.add_all(
            [
                CoachMessage(task_id=planned.id, member=MEMBER["email"], role="user",
                             content="What is the latch seating procedure for the lid?"),
                CoachMessage(
                    task_id=planned.id, member="coach", role="assistant",
                    content="The two-point latch holds the lid shut. I found no seating procedure, only the latch choice.",
                    meta=json.dumps({"sources": [], "notes": []}),
                ),
                CoachMessage(task_id=planned.id, member=MEMBER["email"], role="user",
                             content="Plan my next steps."),
                CoachMessage(
                    task_id=planned.id, member="coach", role="assistant",
                    content=(
                        "**What I found**\n"
                        "- The latch is a two-point draw latch ([Latch design notes (example)](https://docs.google.com/document/d/example)).\n"
                        "- Alfie's latch notes exist but are possibly old.\n\n"
                        "**What's missing**\n"
                        "- No document says how the latch is seated on the lid.\n\n"
                        "**Do this now**\n"
                        "Open the latch notes and write down which lid faces the latch touches.\n\n"
                        "**If you need more help**\n"
                        "```\nI am making the lid for a small underwater robot. It uses a two-point draw latch. "
                        "What do published guides say about seating a draw latch against a gasketed lid? "
                        "Name your sources.\n```\n\n"
                        "**You should end up with**\n"
                        "- A short note listing which faces the latch touches, with a link to the notes.\n"
                        "- A labelled sketch of the lid and latch.\n\n"
                        "**Then:** Lead review comes after Drawing: move to it when the work is ready, and show a lead in person or notify one from your Notebook."
                    ),
                    meta=json.dumps(
                        {
                            "sources": [
                                {"title": "Latch design notes (example)",
                                 "link": "https://docs.google.com/document/d/example", "modified": "2026-09-30"}
                            ],
                            "notes": [],
                            "plan": True,
                        }
                    ),
                ),
            ]
        )
        meta = {
            "sources": [
                {
                    "title": "O-ring groove notes (example)",
                    "link": "https://docs.google.com/document/d/example",
                    "modified": "2026-10-02",
                }
            ],
            "notes": [],
        }
        session.add(
            CoachMessage(
                task_id=task.id,
                member=MEMBER["email"],
                role="user",
                content="Which gasket profile should we use for the lid?",
            )
        )
        session.add(
            CoachMessage(
                task_id=task.id,
                member="coach",
                role="assistant",
                content=(
                    "An O-ring is the confirmed choice for the lid. I can't give a groove "
                    "depth without a source you can open, so take it from the document "
                    "below. Your lead reviews the drawing, not me."
                ),
                meta=json.dumps(meta),
            )
        )
        # Made-up recorded answers (the Record): one replaces an older one.
        old = Decision(
            subsystem="Seals/Waterproofing",
            topic="Baseplate gasket hole clearance",
            decision="0.030 in",
            rationale="",
            status="superseded",
            proposed_by=LEAD["name"],
            confirmed_by=LEAD["name"],
            confirmed_at=now - timedelta(days=9),
        )
        session.add(old)
        session.flush()
        gasket = Decision(
            subsystem="Seals/Waterproofing",
            topic="Baseplate gasket hole clearance",
            decision="0.050 in",
            rationale="From Crush Documentation, 2026-03-30.",
            sources=[
                {
                    "title": "Crush Documentation (example)",
                    "link": "https://docs.google.com/document/d/example",
                    "folder": "",
                    "year": None,
                }
            ],
            status="confirmed",
            proposed_by=LEAD["name"],
            confirmed_by=LEAD["name"],
            confirmed_at=now,
        )
        latch = Decision(
            subsystem=task.subsystem,
            topic="Lid latch",
            decision="McMaster 6082A12 draw latches.",
            rationale="Alfie's latches don't fit Crush's corner radius.",
            status="confirmed",
            proposed_by=LEAD["name"],
            confirmed_by=LEAD["name"],
            confirmed_at=now - timedelta(days=3),
        )
        session.add_all([gasket, latch])
        session.flush()
        old.superseded_by_id = gasket.id
        session.add(DecisionTask(decision_id=latch.id, task_id=task.id))
        # What waits on a lead: one answer to settle with options, one nothing answers,
        # and a suggested task. (G01 above is the work to check.)
        session.add_all(
            [
                AnswerRequest(
                    task_id=task.id,
                    task_code=task.code,
                    subsystem="Seals/Waterproofing",
                    question="Baseplate gasket hole clearance",
                    asked_by=MEMBER["name"],
                    kind="conflict",
                    options=[
                        {
                            "value": "0.050 in",
                            "source": "Crush Documentation",
                            "link": "https://docs.google.com/document/d/example",
                            "date": "2026-03-30",
                        },
                        {
                            "value": "0.030 in",
                            "source": "Seal Calculations",
                            "link": "https://docs.google.com/document/d/example2",
                            "date": "2026-02-10",
                        },
                    ],
                    suggested=0,
                    created_at=now - timedelta(days=1),
                ),
                AnswerRequest(
                    task_id=mine.id,
                    task_code=mine.code,
                    subsystem="Electronics Mounts",
                    question="O-ring lubricant for the window seal",
                    asked_by=MEMBER["name"],
                    kind="none",
                    suggestion="check the Parker handbook, p. 3-15 (a reference, not a team source).",
                    created_at=now - timedelta(hours=5),
                ),
                TaskSuggestion(
                    title="Make a drill jig for the lid latch holes",
                    why="Done when: the jig locates all 8 latch hole pairs from the lid edge.",
                    suggested_by=MEMBER["name"],
                    created_at=now - timedelta(hours=2),
                ),
                TaskSuggestion(
                    title="Print a spare gripper finger",
                    suggested_by=MEMBER["name"],
                    status="added",
                    task_code="G01",
                    created_at=now - timedelta(days=3),
                ),
                TaskSuggestion(
                    title="Re-anodise the old lid",
                    suggested_by=MEMBER["name"],
                    status="dismissed",
                    created_at=now - timedelta(days=5),
                ),
            ]
        )
        # A coach answer whose sources disagree, so M04 shows "Ask a lead to settle this".
        session.add_all(
            [
                CoachMessage(
                    task_id=waiting.id,
                    member=MEMBER["email"],
                    role="user",
                    content="What jaw spacing should the gripper use?",
                ),
                CoachMessage(
                    task_id=waiting.id,
                    member="coach",
                    role="assistant",
                    content=(
                        "**Likely current: 42 mm** from Gripper design notes (2026-10-04). "
                        "The older sheet says 38 mm. A lead should confirm.\n\n"
                        "Next step: ask a lead to confirm the spacing."
                    ),
                    meta=json.dumps({"sources": [], "notes": []}),
                ),
            ]
        )
        # Made-up work notes (the notebook, History, the Record) and whether each reached the
        # Crush document; one write failed, so "Retry write to Drive" shows.
        notes = [
            WorkNote(
                member=MEMBER["email"], member_name=MEMBER["name"], task_id=mine.id,
                task_code=mine.code, subsystem=mine.subsystem,
                did="Fitted the tray to the sled and marked the four mounting holes.",
                why="Marking in place keeps the holes aligned with the sled rails.",
                original="fitted tray to sled, marked 4 holes", posted_at=now - timedelta(hours=3),
            ),
            WorkNote(
                member=MEMBER["email"], member_name=MEMBER["name"], task_id=task.id,
                task_code=task.code, subsystem=task.subsystem,
                did="Faced both lid edges and deburred them.",
                original="faced both lid edges and deburred them", posted_at=now - timedelta(days=2),
            ),
            WorkNote(
                member="jordan@example.edu", member_name="Jordan Demo", task_id=task.id,
                task_code=task.code, subsystem=task.subsystem,
                did="Cut four wall panels to drawing rev C.", why="Rev C moved the latch holes.",
                original="cut four wall panels", posted_at=now - timedelta(days=4),
            ),
        ]
        # Notebook: a published entry with photos and an accepted spec, a follow-up, and a draft
        # with photos and suggested specs (one with no source was dropped), plus a private note.
        notes[0].refers_to_id = None
        notes.append(
            WorkNote(
                member=MEMBER["email"], member_name=MEMBER["name"], task_id=mine.id,
                task_code=mine.code, subsystem=mine.subsystem,
                did="Correction: the sled has six mounting holes, not four.",
                why="I miscounted when marking in place.", original="six holes", state="published",
                posted_at=now - timedelta(hours=1), updated_at=now - timedelta(hours=1),
            )
        )
        draft = WorkNote(
            member=MEMBER["email"], member_name=MEMBER["name"], task_id=mine.id,
            task_code=mine.code, subsystem=mine.subsystem,
            did="Drilled the tray's corner holes and test-fitted two boards.",
            why="Drilling before fitting lets me adjust the board spacing.", original="drilled",
            state="draft", specs_dropped=1, posted_at=now - timedelta(minutes=10),
            updated_at=now - timedelta(minutes=10),
        )
        session.add_all(notes)
        session.add(draft)
        session.flush()
        notes[3].refers_to_id = notes[0].id
        session.add(PrivateNote(member=MEMBER["email"], text="Ask Sam about the tray rails before Friday."))
        session.add(PrivateNote(member=MEMBER["email"], text="The sled rails look slightly bowed. Re-measure with the long straightedge."))
        for owner_note, count in ((notes[0], 2), (draft, 3)):
            for number in range(count):
                data, width, height = sample_photo(number)
                session.add(NotePhoto(note_id=owner_note.id, member=MEMBER["email"], position=number,
                                      size=len(data), width=width, height=height, data=data,
                                      drive_link=("https://drive.google.com/file/d/example/view" if owner_note is notes[0] else None)))
        session.add_all(
            [
                NoteSpec(note_id=notes[0].id, position=0, text="Sled mounting hole spacing 60", original_text="Sled mounting hole spacing 60",
                         unit="mm", source_title="Electrical component sheet (example)",
                         source_link="https://docs.google.com/spreadsheets/d/example", accepted=True),
                NoteSpec(note_id=draft.id, position=0, text="Corner hole diameter 3.4", original_text="Corner hole diameter 3.4",
                         unit="mm", source_title="Electrical component sheet (example)",
                         source_link="https://docs.google.com/spreadsheets/d/example"),
                NoteSpec(note_id=draft.id, position=1, text="Board standoff height 6, edited from 5", original_text="Board standoff height 5",
                         unit="mm", source_title="Tray sub-assembly notes (example)",
                         source_link="https://docs.google.com/document/d/example", accepted=True, edited=True),
            ]
        )
        session.add_all(
            [
                DriveWrite(kind="note", ref_id=notes[3].id, status="written",
                           tab_title="Enclosure", tab_id="t.0", written_at=now),
                DriveWrite(kind="note", ref_id=notes[0].id, status="written",
                           tab_title="Enclosure", tab_id="t.0", written_at=now),
                DriveWrite(kind="note", ref_id=notes[1].id, status="failed", attempts=1,
                           error="Google wouldn't let the app write to the Crush document. "
                                 "Share it with the app's service account as an editor."),
                DriveWrite(kind="note", ref_id=notes[2].id, status="written",
                           tab_title="General", tab_id="t.4", used_general=True, written_at=now),
                DriveWrite(kind="answer", ref_id=latch.id, status="written",
                           tab_title="Enclosure", tab_id="t.0", written_at=now),
            ]
        )
        # The Timeline: made-up start and finish days for the sample tasks (M01, M05 and A01
        # stay not started, so each panel's foot line shows), two icons picked, and one task
        # with two owners.
        by_code = {t.code: t for t in session.exec(select(Task)).all()}
        by_code["T01"].owner = "Jordan Demo, Sam Example"

        def moves(code, started, finished=None, asked=None):
            task = by_code[code]
            session.add(TaskEvent(task_id=task.id, actor=task.owner or "Someone", kind="start",
                                  from_status="todo", to_status="in_progress",
                                  created_at=now - timedelta(days=started)))
            if asked:
                session.add(TaskEvent(task_id=task.id, actor=task.owner or "Someone", kind="advance",
                                      from_status="in_progress", to_status="needs_review",
                                      created_at=now - timedelta(days=asked)))
            if finished:
                session.add(TaskEvent(task_id=task.id, actor=task.owner or "Someone", kind="advance",
                                      from_status="in_progress", to_status="done",
                                      created_at=now - timedelta(days=finished)))

        moves("M02", 31)
        moves("M03", 38, finished=17)
        moves("M04", 22)
        moves("E02", 26, finished=12)
        moves("G01", 19)
        moves("T01", 28, finished=9)
        session.add_all(
            [
                MemberProfile(email=MEMBER["email"], icon="submarine", display_name="Riley",
                              full_name=MEMBER["name"]),
                MemberProfile(email="sam@example.edu", icon="wrench", display_name="",
                              full_name="Sam Example"),
                MemberProfile(email="jordan@example.edu", icon="octopus", display_name="Jordan D",
                              full_name="Jordan Demo"),
            ]
        )
        # A made-up Drive sync state, so /admin shows real-looking numbers.
        session.add(
            SyncState(
                id=1,
                last_incremental_sync=utc_now(),
                file_count=412,
                chunk_count=2380,
                error_count=3,
            )
        )
        session.commit()


def wait_for(url: str, tries: int = 100) -> None:
    for _ in range(tries):
        try:
            urllib.request.urlopen(url, timeout=1)
            return
        except OSError:
            time.sleep(0.1)
    raise SystemExit(f"The app did not start at {url}")


def pick_pages(wanted: list[str]) -> tuple:
    """The PAGES rows for the given items: a path ("/tasks": its first row) or a row name ("home-lead")."""
    rows = []
    for item in wanted:
        match = next((row for row in PAGES if item in (row[0], row[1])), None)
        if match is None:
            known = ", ".join(f"{row[0]} ({row[1]})" for row in PAGES)
            raise SystemExit(f"No page called {item!r}. Pages: {known}")
        if match not in rows:
            rows.append(match)
    return tuple(rows)


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Screenshot the app against throwaway sample data.")
    parser.add_argument("--pages", nargs="+", metavar="PAGE",
                        help="only these pages, each a path (/tasks) or a name from PAGES (tasks); default all")
    parser.add_argument("--out", type=Path, default=OUT, help="folder for the PNGs (default .context/screenshots)")
    parser.add_argument("--widths", nargs="+", type=int, metavar="PX", default=list(WIDTHS),
                        help="viewport widths in px; default 375 1280")
    parser.add_argument("--scheme", choices=("light", "dark", "both"), default="both",
                        help="colour scheme(s); default both")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    pages = pick_pages(args.pages) if args.pages else PAGES
    out = args.out
    schemes = SCHEMES if args.scheme == "both" else (args.scheme,)
    widths = tuple(args.widths)
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print(
            "Playwright is not installed. Run:\n"
            "  .venv/bin/pip install -r requirements-dev.txt\n"
            "  .venv/bin/playwright install chromium"
        )
        return 1

    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(
            DATABASE_URL=f"sqlite:///{tmp}/screenshots.db",
            SESSION_SECRET=SESSION_SECRET,
            SESSION_COOKIE_SECURE="false",
            GLASSROOM_API_KEY="sk-screenshots-not-a-real-key",
            GOOGLE_OAUTH_CLIENT_ID="screenshots-client-id",
            GOOGLE_OAUTH_CLIENT_SECRET="screenshots-client-secret",
            ALLOWED_EMAILS=f"{MEMBER['email']},{LEAD['email']}",
            ALLOWED_DOMAIN="",
            LEAD_EMAILS=LEAD["email"],
            # A placeholder, not a document: only the links on the Record use it.
            DECISIONS_DOC_ID="screenshots-placeholder-document",
        )
        seed()

        port = free_port()
        base = f"http://127.0.0.1:{port}"
        server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "main:app", "--port", str(port)],
            cwd=SRC,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        out.mkdir(parents=True, exist_ok=True)
        problems = []
        try:
            wait_for(f"{base}/health")
            with sync_playwright() as p:
                browser = p.chromium.launch()
                for width, scheme in ((w, c) for w in widths for c in schemes):
                    suffix = "" if scheme == "light" else "-dark"
                    contexts = {}
                    for who, user in (("member", MEMBER), ("lead", LEAD), ("guest", None)):
                        context = browser.new_context(
                            viewport={"width": width, "height": 900},
                            color_scheme=scheme,
                        )
                        if user is not None:
                            context.add_cookies(
                                [
                                    {
                                        "name": "crush_coach_session",
                                        "value": session_cookie(user),
                                        "url": base,
                                    }
                                ]
                            )
                        contexts[who] = context
                    for name, path, who in pages:
                        page = contexts[who].new_page()
                        response = page.goto(f"{base}{path}")
                        page.wait_for_load_state("networkidle")
                        page.evaluate("document.fonts.ready")
                        target = out / f"{name}{suffix}-{width}.png"
                        page.screenshot(path=str(target), full_page=True)
                        overflow = page.evaluate(
                            "document.documentElement.scrollWidth - innerWidth"
                        )
                        print(
                            f"{response.status} {path} at {width}px ({scheme}) -> {shown(target)}"
                        )
                        expected = EXPECTED_STATUS.get(name, 200)
                        if response.status != expected:
                            problems.append(f"{path} returned {response.status}")
                        if name == "timeline":
                            # On a phone the chart opens scrolled so Today is in view; on a wide
                            # screen it fits and doesn't move.
                            seen = page.evaluate(
                                """() => {
                                    const box = document.getElementById("timeline");
                                    const line = document.querySelector(".tl-track--axis").getBoundingClientRect();
                                    const labels = box.querySelector(".tl-axis .tl-label").offsetWidth;
                                    const edge = box.getBoundingClientRect();
                                    const x = line.left + line.width * parseFloat(box.dataset.today) / 100;
                                    return {moved: box.scrollLeft > 0, visible: x > edge.left + labels && x < edge.right};
                                }"""
                            )
                            if width <= 820 and not (seen["moved"] and seen["visible"]):
                                problems.append(f"the timeline did not open with Today in view at {width}px ({scheme})")
                            if width > 820 and seen["moved"]:
                                problems.append(f"the timeline scrolled sideways at {width}px ({scheme})")
                        if overflow > 0:
                            problems.append(
                                f"{path} scrolls sideways by {overflow}px at {width}px ({scheme})"
                            )
                        page.close()
                    # The Notebook side panel, open: press the top bar button on a task page and
                    # on Home, then look at its other two tabs.
                    for name, path in DRAWERS if not args.pages else ():
                        page = contexts["member"].new_page()
                        page.goto(f"{base}{path}")
                        page.wait_for_load_state("networkidle")
                        page.click("[data-notebook-open]")
                        page.wait_for_selector("#notebook[open] textarea")
                        page.wait_for_load_state("networkidle")
                        target = out / f"{name}{suffix}-{width}.png"
                        page.screenshot(path=str(target))
                        print(f"opened the Notebook on {path} at {width}px ({scheme}) -> {shown(target)}")
                        if name == "drawer-task":
                            # The arrow: the earlier records in place of Today's entry.
                            page.click('#notebook-body [aria-label="Show earlier records"]')
                            page.wait_for_selector("#notebook-body [data-nbswap-view]")
                            page.wait_for_timeout(300)  # the slide
                            target = out / f"drawer-swapped{suffix}-{width}.png"
                            page.screenshot(path=str(target))
                            print(f"pressed the arrow at {width}px ({scheme}) -> {shown(target)}")
                            for slug, label in DRAWER_TABS:
                                page.click(f'#notebook-body .sidepanel__tabs a:has-text("{label}")')
                                page.wait_for_selector(f'#notebook-body .sidepanel__tabs a[aria-current="true"]:has-text("{label}")')
                                page.wait_for_load_state("networkidle")
                                target = out / f"drawer-{slug}{suffix}-{width}.png"
                                page.screenshot(path=str(target))
                                print(f"opened the Notebook's {label} tab at {width}px ({scheme}) -> {shown(target)}")
                        page.close()
                    for context in contexts.values():
                        context.close()
                browser.close()
        finally:
            server.terminate()
            server.wait(timeout=10)

    for problem in problems:
        print(f"PROBLEM: {problem}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
