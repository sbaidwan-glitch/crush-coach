# Crush Coach design: "Polar"

Navy instrument panels on a pale page, one orange accent, rounded 4px corners. Mono for codes, counts and labels; Manrope for everything you read. Calm and readable first; the motion is slow, decorative and always optional.

**Source of truth:** `docs/concepts/polar.html` and `polar.css` (open the page in a browser; its animations work), with the screenshots `polar-light-1440.png`, `polar-dark-1440.png`, `polar-light-390.png`, `polar-dark-390.png`. The app's tokens are `src/static/styles/tokens.css` (light) and `theme.css` (dark, the shell, Home). The older concept pages in `docs/concepts/` (`home.html`, `tasks.html`, ...) are the Drafting design this replaced and are kept only for their page structure.

## Pages

| Route | Who it's for | What it answers |
|---|---|---|
| `/` (Home) | every member | What should I do next? |
| `/build` (Build) | everyone (signed-out too) | How far along is Crush? |
| `/tasks` | everyone, mostly leads | Where is the team? |
| `/tasks/{code}` | the task's owner | How do I do this task, and what's its state? |
| `/inbox` | leads | What is waiting on me? |
| `/timeline`, `/record`, `/notebook`, `/profile`, `/admin` | | |

Only Home and Build are laid out as the concept. Every other page keeps its own layout and takes the new look through the shared tokens and components (`.panel`, `.btn`, `.status`, rows, fields).

**Home** (`/`): header (eyebrow "Crush / Build phase", title "Home"; no tagline lines, no action buttons in the header), then, top to bottom and nothing else: (1) three tiles (**Notes this week**: published notes only, plus "N drafts of yours" when the member has drafts; **Your tasks in review**, whose subtext says "Waiting for a lead to see" and counts the member's tasks with an unanswered notification; **Available tasks**), (2) the **Available tasks** list, a paper panel (`.panel--available.home-list`, the one orange top rule) the full width of the content area, the main thing on the page: up to six rows (`home_row`: code, the title as a link to the task page, "Subsystem · Type", an arrow; 19px titles, 22px of space per row; no Claim buttons, a task is claimed on its own page) and "View all N →", (3) **one button**, a primary `btn--large` link below the list: **Continue task** (the member's task in progress, or on a review stage if nothing else is) or **Start task** (the member's own unstarted task, else the first available task), going to that task's page; no button when there is nothing to start. Home has no coach preview, Next step block, stage strip, robot image, gauge, bars, "Log today's work" button or Notebook banner (the Notebook is in the sidebar; the "You worked on M06 today" nudge lives on every page, see rule 13). Under 1100px the tiles stack; at phone width (390px) the button is full width. Signed-out visitors see the same page as a preview: only the Available tile (a real count), up to six blurred made-up task titles (`board.preview_tasks`, so no real title, owner or task link is in the page), and no button.

**Build** (`/build`, the tab after Tasks): header (eyebrow "Crush / Build phase", title "Build"), then two navy instrument panels side by side (one column under 1100px): **Vehicle overview** (Crush on the blueprint grid with a tag per part from `progress.SUBSYSTEM_GROUPS`) and **Progress** (the gauge, a bar per subsystem, Open build map). All numbers come from `progress.py` through the tasks' statuses: no placeholders, an empty database draws 0%. The page has no task titles or names, so signed-out visitors see it too, with real numbers.
The task page's coach section has `id="coach"`; arriving with `#coach` focuses its message box (nothing is sent). Home's empty state: no unclaimed tasks → "Every task has an owner."

**Tasks**: filters All / Mine / Unclaimed / Needs review; counts box; one flush panel per subsystem with a ruler progress bar (one tick per task) and task rows; Suggest a task. **Notebook** (`/notebook`, and the side panel): Today's entry, Earlier, Private notes (see the Today | Earlier toggle). **Task**: Coach thread on the left, always open; on the right, four closed sections: **Progress**, **Type and steps** (leads only), **About this task**, **History** (see Folded sections). Under 820px they stack below the coach.

**The Today | Earlier toggle** (Notebook): a two-segment control that shows the earlier entries in place of Today's entry without changing page or tab. On `/notebook` it sits in the card header beside **Private notes**; in the side panel, under the tabs on Today's entry. The segments are small buttons with 4px corners, a 4px gap between them: the selected one is the orange fill with navy text, the other is outlined. Labels are Manrope; the count in **Earlier (N)** is JetBrains Mono, and is left out when there are no entries. It is a `tablist` (`role="tab"`, `aria-selected`, `aria-controls`): the arrow keys, Home and End move between the segments and show them, and only the selected one is in the Tab order. The content (not the header) slides in horizontally, 0.25 s, CSS only, off under reduced motion; the card title changes with it ("Today's entry" / "Earlier records"). Today's entry is only hidden while Earlier shows, so typed text is kept. The header wraps on a phone: title first, then the toggle and Private notes. Crush Doc stays in the page header (the panel's bar), above all of this.

**Folded sections** (the task page's right column): a paper panel holding a native `<details>`/`<summary>`, no JavaScript. Closed, it shows only the section title (an `h2`) and a chevron pointing down; open, the chevron points up. The whole row is the click target and takes the orange focus outline; Enter and Space toggle it. Each opens on its own: opening one never closes another. Status, Stage, Owner and the stage buttons are inside Progress. A section opens by itself only when it has something the person must see: the step editor handed back unsaved, or a failure loading Recorded answers or History. On a wide screen with a mouse the coach's message box takes keyboard focus when the page opens (without scrolling).

## Rules

1. **Corners are 4px** (`--radius`) on panels, buttons, tags, fields and boxes. Never square, never a pill. The only things not rounded by this are the status marks' own shapes (square for "needs review", diamond for a subsystem). 1px borders, no shadows (only the Crush render has a drop shadow).
2. **Panels.** Two kinds. A **navy instrument panel** (`.panel--navy`; Build's Vehicle overview and Progress) re-points the page's colour tokens to the panel set (`--panel`, `--panel-ink`, `--panel-muted`, `--panel-rule`, `--panel-inset`), so rows, status marks, fields and buttons inside it need no rules of their own. Every other panel is **paper** (`.panel`: `--paper` with a `--paper-line` border). Panels have **no coloured top rule and no tint**. The only top rules in the app: the orange rule on Home's **Available tasks** list, and the navy (orange on the last) top rule on the **tiles**; they belong to those components. Do not add `data-tone`.
3. **Type:** Manrope for text; JetBrains Mono for task codes, ids, counts, the nav, eyebrows, pills and meta lines. No other fonts. Sizes come from tokens: 40 page title (32 on phones), 21 panel title, 15 body, 13 meta, 12 status. Uppercase mono only for small labels.
4. **Colour:** one accent, orange (`--orange`): the active nav item, primary buttons, the current step, bars, the gauge. **Text on orange is dark navy (`--on-orange`)**: white on orange fails contrast. Orange as *text* is `--orange-text-on-page` or `--orange-text-on-panel` (darker on pale, lighter on navy). Links and the "needs review" mark use it; in progress is blue (`--info`); done is green (`--ok`); errors are `--danger`. Subsystem colours (`--color-sub-1…5`) appear only on progress rulers, diamonds and Timeline bars; Build's bars are orange. The one blue button is **Notify team lead for review** (`.btn--notify`: `--info` fill, `--on-ink` text, 4.5:1 in both themes): it tells a lead something rather than doing the main thing, so it is a secondary button that is not orange and not an outline.
5. **Status is never colour alone.** To do = open circle, In progress = half circle, Needs review = filled square, Done = filled circle. Always with a text label (except inside a render tag, where the tag text says done/total).
6. **Coach messages:** the member's message is a filled box offset right; the coach's has an orange left rule. Sources are a ruled list of links with type and date. "Next step:" sits in a tile-coloured box at the end. Conflicts sit in a review-coloured box that leads with **Likely current: …**. Errors keep the member's question, say what failed in plain words and offer Retry. While waiting, show the scanning bar with what it's doing; respect reduced motion.
7. **Progress** is drawn two ways, nowhere else: the **ruler** (`.pbar`: ticks above, one space per task; a bar below in the subsystem's colour, solid = done, mid tint = in progress, light tint = not started) on Tasks, Timeline and wherever a part is shown; and the **gauge and bars** on the Build tab (an SVG ring and a 4px bar per subsystem), both computed from the real numbers in `progress.py`.
8. **Buttons:** one primary (orange fill, navy text) per panel at most (a selected toggle segment is a state, not an action, and doesn't count). Secondary = outlined (`.btn`); on a navy panel it is the `--panel-btn` fill. Small buttons inside rows.
9. **Navigation:** a navy sidebar: the CRUSH wordmark and "Underwater robotics", a numbered mono nav (01 Home, 02 Inbox with the Needs-you count for leads, 03 Tasks with the open count, 04 Build, 05 Timeline, 06 Notebook, 07 Team record; numbered in the order shown, so a member, who has no Inbox, sees Tasks as 02 and Build as 03), the orange active item (`aria-current="page"`), the sonar graphic, the workspace name, and a bottom row with **Lead / Admin** (a link to `/admin`, leads only) and the **Light/Dark** button. Under 820px the sidebar is a bottom tab bar of labels only (no numbers or counts; it scrolls sideways if it has to; Lead / Admin and Light/Dark are tabs at its end). The Notebook button (not on Home) and the member's icon chip stay in the page header. Dark mode follows the system until someone presses Light/Dark; the choice is kept in `localStorage` as `cc-theme` and a script in `<head>` applies it before first paint. Dark overrides tokens only.
10. **Accessibility:** every control has a visible label; `aria-current` marks the current page and the current step; **keyboard focus is a 2px orange outline** (`:focus-visible`, 2px offset) on every control; muted text passes 4.5:1 on every surface it sits on. Check every page at 375px and 1280px, in both themes.
11. **The model is never called on page load.** Home and Build only read the database.
12. **Animation** is CSS only, slow and decorative: the sonar sweep, Crush's slow bob, the gauge's tick ring turning, the gauge arc and bars filling in (Build), and each Home and Build block fading up once. Decorations are `aria-hidden`. **Every animation is off under `prefers-reduced-motion` and in print** (`theme.css` ends with both rules), and the page must be complete without them: the gauge and bars are drawn at their final state and their animation only runs *from* empty, so turning it off leaves them full. Nothing animates on click, and nothing moves faster than a second except the one-time fills and the Notebook's Today | Earlier slide.

13a. **The notify pop-up**: after "Notify team lead for review" a `<dialog>` is centred over a page blurred with `backdrop-filter`: title, one question, a text box, **Send message**, an X, and a 4px bar at its foot (the timer, 10 s; it waits while the member types). It is never drawn inside the Notebook side panel, which stays free of notices for it.
13. **The Notebook nudge** ("You worked on CODE today. Write today's entry while you remember it.", with **Write today's entry** and **Not today**) is not part of any page's layout. `base.html` renders it hidden on every signed-in page when `notebook.banner` says there is something to write up, and `notebook.js` shows it **only on exit intent**: the pointer leaving the top of the window (no button pressed), or the tab becoming hidden and then returning. It is a small dismissible corner prompt (`role="status"`, no backdrop, never takes focus, closes on Esc and on Not today, not printed), shown at most once per local day per member, never while the Notebook drawer is open, and never again after Not today or after the Notebook was opened. No timers, no polling. After "Move to next stage" nothing opens by itself: the next page shows a small confirmation (`#move-toast`, the same box at the top right so it never covers the nudge, `role="status"`, a Dismiss button) with a **Write today's entry** link that opens the Notebook on the task.

## Accessibility: contrast

WCAG 2.1 AA, measured from the tokens. `tests/test_design_tokens.py` (`CONTRAST_PAIRS`) fails if any pair drops below 4.5:1 in light or dark, so this table cannot drift. The lowest pair is 5.1:1.

| Text on background | Where | Light | Dark |
|---|---|---|---|
| `ink` on `page` | Body text on the page | 13.6 | 16.6 |
| `muted` on `page` | Muted text on the page | 6.2 | 8.8 |
| `orange-text-on-page` on `page` | Eyebrow, links on the page | 5.1 | 9.2 |
| `ink` on `paper` | Text on a paper panel | 15.4 | 15.2 |
| `muted` on `paper` | Muted text on paper | 7.0 | 8.0 |
| `orange-text-on-page` on `paper` | Links, review mark | 5.7 | 8.4 |
| `info` on `paper` | In-progress mark | 7.1 | 8.6 |
| `ok` on `paper` | Done mark | 6.2 | 8.5 |
| `danger` on `paper` | Error text | 6.4 | 8.4 |
| `ink` / `muted` / orange on `field` | Text in a field | 14.1 / 6.5 / 5.3 | 13.4 / 7.1 / 7.4 |
| `tile-ink` / `tile-muted` / `muted` on `tile` | Tiles, the nudge, Next-step box | 11.3 / 5.7 / 5.2 | 14.2 / 7.5 / 7.5 |
| `panel-ink` on `panel` | Text on a navy panel | 11.9 | 13.9 |
| `panel-muted` on `panel` | Muted text on navy | 6.9 | 7.7 |
| `orange-text-on-panel` on `panel` | Accent text on navy | 6.6 | 7.7 |
| `info-on-panel` / `ok-on-panel` / `danger-on-panel` on `panel` | Status marks, errors on navy | 6.7 / 6.7 / 6.5 | 7.9 / 7.8 / 7.7 |
| `panel-ink` / `panel-muted` / orange on `panel-inset` | Steps, pills, Next step on navy | 9.7 / 5.7 / 5.4 | 15.2 / 8.4 / 8.4 |
| `panel-ink` on `panel-btn` | Secondary button on navy | 8.4 | 11.0 |
| `on-orange` on `orange` | Primary button, active nav, current step | 6.4 | 7.1 |
| `side-ink` on `side` | Sidebar links | 8.1 | 7.7 |
| `panel-ink` on `side` | Wordmark | 11.9 | 17.2 |
| `orange-text-on-panel` on `side` | Mode button | 6.6 | 9.5 |

Fixed while building this: the page's orange link text is 4.2:1 on a tile, so links on tiles and in Next-step boxes use the tile's ink, underlined. White on orange is 2.7:1 (light) and 2.5:1 (dark) and is never used.

## Assets

- Fonts: `src/static/fonts/manrope/` and `src/static/fonts/jetbrains-mono/` (woff2, latin, with `OFL.txt` licences). Nothing else.
- `src/static/img/crush.png`: CAD render of Crush with a transparent background. Tag positions on Build are percentages of the image; they live in `progress.SUBSYSTEM_GROUPS` (one dict), so they are easy to move if the render changes.
