---
name: caf-guide
description: Context, workflow and recipes for CAF Guide (folder Guild-forms), the user's live Anvil flashcard app about the Canadian Armed Forces at cafguide.yourupskill.com, built as native Anvil Forms (Python + HTML templates, a layout, RepeatingPanels). Load this before any feature request, bug fix, restyle, content change or deploy for that app ("add a feature", "change the study page", "make more cards", "push it live").
---

# CAF Guide: working on the app

**What it is:** CAF Guide is an active-recall flashcard app about the Canadian Armed Forces.
- Each card shows a question. The learner clicks to reveal the answer, then rates it **Still learning** or **Got it**.
- Leitner boxes schedule the cards, and there is a daily review of due cards.
- The content is a numbered learning path of 37 modules (about 2,600 cards, 2026-11-28). Header button **Lookup** = acronym
  dictionary (`theme/assets/acronyms.js`) with a Google search fallback.

**Where it lives:**
- Folder `C:\Users\arkvi\Documents\CLAUDE\Guild-forms\` = the git clone of **github.com/arkulinskis/Guild**. "git"
  layout: the folder *is* the Anvil app. Anvil pulls `master`; pushing master is the deploy. Live: https://cafguide.yourupskill.com/
- Native Anvil Forms since 2026-11-09 (branch `forms`, merged at the user's request). The old JavaScript source
  `Guild\anvil-quiz` is retired (its deploy.py refuses to run) but still holds the **card content pipeline**
  (`cards_src/`, `materials/`, `tools/build_modules.py`, `modules/*.json`): see *Content* below.
- **APP_MAP.md** is the code map: read it first, then open only the files it points to.

**What the user wants:**
- No multiple choice, ever. Active recall is the point.
- The site must say clearly that it is an unofficial project by a civilian (footer of `Layouts/Shell`). Keep that wording whenever you change text.
- Claude deploys; never ask the user to paste code into Anvil.
- They're happy with the navy/red/olive look. Mobile-first (390 px), light and dark.

## Workflow for any change

The app has real users (since Oct 2026), but since 2026-12-18 it deploys like every other app: test, then push
to `master` (Anvil follows master). If master is blocked, push a branch instead.

1. `git pull --ff-only` (Anvil commits "Edited ..." when the user changes something in the IDE; read those commits).
2. Edit a page's template and Python side by side (`client_code/Pages/X/form_template.html` + `__init__.py`).
3. `python tools/check.py` (no -I) -> **ALL CHECKS PASSED** (Anvil validator, JS syntax, asset hashes, server tests, design check).
4. `python -I tools/ui_test.py` (Docker Desktop running) -> **ALL UI TESTS PASSED** (flow, phone 390 px, admin, a11y,
   design). `--shots DIR` = screenshots of every page: Read them.
5. Commit only your files as the user's git identity ending with
   `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`; push the branch.
   New tables/columns: tell the user to accept the **Schema Mismatch** alert ("The schema of the source code is correct");
   until they do, the app errors with `NoSuchColumnError`.

## Architecture

```
anvil.yaml            startup module; db_schema (single source of truth); head_html (SEO, legal kit, theme assets ?v=)
client_code/
  startup.py          get_me, Privacy & Terms kit, router.start()
  router.py           PAGES (who may open each page), _form (page -> Form), go/href; NAV = [] (header has Lookup + account menu)
  state.py            me(), call() (adds the guest_ prefix in guest mode; {"ok": False} -> toast), toast(), dates
  auth.py, legal.py   sign in/up/reset/Continue with Google (on since 2026-12-23); Privacy & Terms (from APP_MAKER/legal-kit, don't edit here)
  Layouts/Shell       header + account menu + Lookup + footer (disclaimer + the four standard links)
  Pages/              Auth, Home (learning path), Collection (= module page), Study (study session + daily review),
                      Profile, Curriculum (admin: manage modules/parts/cards; also serves #admin)
  Items/              ModuleRow, PartRow, SessionRow, HistoryRow, ProgressRow, StillCard, Cur*, Acronym, Seg, Swatch
  Dialogs/            Edit, Preview, Plan (mission plan: track + target date)
server_code/          QuizService.py (ALL data access, scheduling, XP/streak, import, guest twins), DemoData.py,
                      legal_server.py, SchemaCheck
theme/assets/         app.css (tokens + pages), app-kit.js, acronyms.js, legal-kit.js, theme.css (spinner)
tools/                check.py, assets.py, build_icons.py, ui_test.py + ui/, testing/ (server tests + mock), live/
```

Patterns (pages, lists, dialogs, buttons, a11y, design kit) are those of
`C:\Users\arkvi\Documents\CLAUDE\APP_MAKER\template-forms\.claude\skills\__APP_KEY__\SKILL.md`: follow that guide's
"How things are done here" section.

## Product rules the code depends on

- **Server API** (`QuizService.py`): `get_me`, `update_profile`, `get_home`, `get_collection`, `get_study`,
  `rate_card(question_id, knew, today)`, `finish_session(quiz_id, ratings, today, collection_id)`, `get_profile`.
  Admin-only (`_require_admin()`, return `{ok, error}`): `import_quiz_json`, `seed_demo`, `admin_curriculum`,
  `admin_part_cards`, `admin_save_module|part|card`, `admin_delete(kind, id)`, `admin_export`. Deleting a part keeps
  its sessions with `quiz=None` and `ratings={"removed": {...}}`.
- **Guest mode** ("Try it without signing in"): `start_guest` / `end_guest` plus a `guest_<name>` twin of every
  learner call; signed-in callables keep `require_user=True`. Both call one internal `_<name>(user, ...)`; guest data
  lives in `anvil.server.session`, never in tables. A new learner function needs both versions and a guest test in
  `tools/testing/test_server.py`.
- **Keep guest progress** (2026-11-20): the guest strip's and Profile's "Sign in or create an account" call
  `auth.leave_guest_keep()` (no `end_guest`; a `guest_export()` copy goes into sessionStorage `qb.guestKeep`), the
  Auth page shows "Your guest progress will be added...", and `auth._signed_in()` calls `claim_guest(today, kept)`
  directly (not `state.learn`) before anything else. The server trusts `anvil.server.session["guest"]` and only falls
  back to the checked browser copy (`_clean_kept`). Merge: new cards added, the newer `last_reviewed` wins (a newer box
  is never lowered), sessions added with `ratings={"module", "from_guest": True, "guest_id"}` (a second claim of the
  same guest id adds nothing), XP adds up, streaks join (`_merge_streak`), plan and shields carried over.
  "Exit guest mode" (menu) still discards.
- **Mission plan**: `TRACKS` / `PLAN_LABELS` in QuizService.py (module numbers = `collections.position`, missing ones
  skipped). Table `plans` (user, track, target_date, label, updated); guests keep `plan` in their session dict.
  `save_plan` / `guest_save_plan` validate (track, date tomorrow..2 years, label). `get_home` adds `plan` (Ready = box
  2+, Shaky = seen with box 0-1, Not started; `days_left`; `new_per_day` = not started / (days left - 7 when more than
  14 days are left, else days left)), `plan_ready` (False while the table is missing: the card hides), `tracks`,
  `away_days`. "Continue" walks the track's parts first; Home's filter row gains "My track".
- **Comeback kit**: optional `users.shields` read through `_shields()` (None = column missing = old streak rules).
  `_finish_session`: a gap of 1..shields missed days keeps the streak (shields spent); each new multiple of 7 earns one
  (max 2); returns `shield_used` / `shield_earned`. `_current_streak` keeps a streak alive while shields can cover the
  gap. Home: shield count on the streak tile + hint; "welcome back" Continue card when more than 50 are due or after
  3+ days away (`#review/light` = a 25-card session). Study intro: size switch 10 · 25 · 50 (`sessSize` on this
  device, default 50 = the old limit); `_start` takes the first N (most overdue first).
- The browser sends `today`; `_client_today` accepts it only within ±1 day of UTC.
- Scheduling: "Got it" -> `box + 1`, due after `BOX_INTERVALS = [0,1,3,7,16,35,90]` days; "Still learning" -> box 0,
  due today. Learned = box ≥ 1, mastered = box ≥ 4, module complete = all its cards learned.
- Tables: `users` (+ display_name, bio, avatar_color, is_admin, xp, streak, shields, last_active, legal_*), `plans`, `collections`
  (= modules, `position`), `quizzes` (= parts: position, card_count, source), `questions` (text, answer,
  explanation, concept), `card_state` (user × card: box, due, reviews, lapses), `sessions`.
- **New Dawn round (2026-12-26, branch `new-dawn`):**
  - **The rack** (Home, landing example): `Components/Rack` + `theme/assets/cg-nd.js`. Five lamps = `hold` % from the card boxes
    (`QuizService`), amber lamp = cards due, `suggest` picks the module to pull out first.
  - **Type my answers** (Study switch, landing demo): `client_code/compare.py` marks the key words you named. It never grades: the
    learner still presses Got it / Still learning. No multiple choice anywhere.
  - **Undo** (button or U): `undo_rating` puts the card's box, due date and counts back exactly. Not available after the last card.
  - **Tough cards**: scope `tough` in `get_study`, cards missed three times or more (`_is_tough`), worst first.
  - **Rehearsal, Listen, Print**: `server_code/StudyExtras.py`, pages `#rehearse`, `#listen`, `#print/<id>`. Free: 5 questions, 5 cards,
    one sheet of 8. Longer needs lifetime access ($9 once, `lifetime_config.py`); gate off = everything open. Nothing that was free
    before this round may ever move behind the gate.
  - **Public pages** `/learn` and `/learn/<n>-<slug>` (`learn_pages.py`): only the modules in its list, never add one that isn't written
    from a plainly public official source. "Try" links are `#try/<number>`.
  - **Starter module 39** (`StarterModule.py`): added by an admin with the button on Profile, not automatically.
  - Every sheet in the print CSS must stay under 259 mm high (Letter), or blank pages appear and two-sided printing breaks.

- **Round 2 (2026-12-27, branch `new-dawn`):**
  - **Shared rules** `client_code/boxes.py` (box steps, daily set, weak deck, forecast) and `client_code/tipcheck.py` (words a tip may not
    contain) are imported by the browser and the server. Change a rule there, never in one copy.
  - **Answers and offline**: members' ratings go to the device first (`client_code/offline.py`, IndexedDB in `theme/assets/cg-store.js`), then
    through `offline_sync` (`server_code/Offline.py`). Each answer has an id and its own time; `card_state.history` keeps the last ones so an
    answer that arrives late is put in its place and one that arrives twice counts once. `card_state.history` empty = an old card: its box
    and counts stay as they are. Guests keep the plain calls. `now()` = no signal: only the pages in `offline.PAGES` open then.
    Import every Python module a page needs at start-up, or it fails offline.
  - **Today's set** (`#today`), **weak spots** (`#weak`), `plans.max_new` (10 to 40 new cards a day).
  - **Facts** for Quick-fire, Sound it out, Packing and the app's own tips: `client_code/facts.py`, each with its public link and the date read
    (`READ`). Only official public pages; badges in words only (pictures need a licence).
  - **Card care** (`#care`, admins; `server_code/CardCare.py`): reports, French versions (learners see approved ones only; an English edit sends
    them back to waiting), tips. No free text in reports, on purpose.
  - **Partner** (`#partner`, `server_code/Partner.py`): one deck, two seats with hashed keys, 7 days, names and marks wiped at the end.
  - Test: `tools/testing/test_offline.py` (in tools/check.py). Run it after any change to boxes, ratings or sessions.

## Content (cards)

- Edit `Guild\anvil-quiz\cards_src\NN-name.txt` (`@module` / `@part` / `## concept` / `Q:` / `A:` / `E:`), then in
  `Guild\anvil-quiz` run `python -I tools/build_modules.py` -> `modules/*.json`.
- The user uploads them at **Profile → Import learning modules** (or Curriculum). Re-importing updates cards and keeps
  progress on unchanged questions.
- Material is in `Guild\anvil-quiz\materials\`, 01–38 with **06 missing**. Questions stand alone, short answers, no crude content.
- **Course expansion (2026-11-28, merged to master 2026-12-18):** modules 31–38 added (Joining the CAF and BMQ, Military
  justice and the Code of Service Discipline, the RCN, the RCAF and NORAD, the Reserve Force and Rangers, Indigenous
  peoples and the CAF, CAF operations today, Canada at war). Their `materials/31-38` files list the official sources
  (canada.ca, forces.ca, veterans.gc.ca) and the facts used. Many modules end with a **Scenarios** part (worked
  examples: `Q: Scenario: <situation> ...` -> what applies, with `E:` reasoning) and `Common mix-up:` cards; keep
  that style for new work. Date-sensitive facts say "as of November 2026" or name the fleet list's year.
- After changing cards: `python -I tools/build_modules.py`, then `python -I tools/build_acronyms.py` and copy
  `Guild\anvil-quiz\assets\acronyms.js` to `theme/assets/acronyms.js` here (set `acronyms.js?v=` to sha1[:10]).
  New module numbers also go into `TRACKS` in QuizService.py.

## Gotchas

- **Live test account:** `claude-test@example.com`; password in `Guild\anvil-quiz\tools\live\.test-account-password.txt`.
  Not an admin; the user's own account is the admin.
- No `gh` CLI: pushes go over HTTPS through Git Credential Manager; if it asks for sign-in, tell the user.
- Heredocs in the Bash tool mangle quotes: write files with the Write tool.
- The template guide's gotchas (local App Server lag, alert widths, headless Chrome) apply here too.
- `client_code/Pages/Study/__init__.py` and `Dialogs/Preview/__init__.py` are stored with CRLF line endings in git:
  keep them that way in patch scripts (or the whole file shows as changed).
- `tools/assets.py` re-dumps anvil.yaml with sorted keys (a huge diff on this repo's hand-ordered file): after a CSS
  change you can instead set `app.css?v=` to `sha1(file)[:10]` by hand.
- Privacy & Terms facts for the improve-2026-11 features (study plan, guest progress joining an account, session size)
  are in `APP_MAKER/legal-kit/apps/guild.json` since the merge on 2026-12-18.

## Privacy & Terms (legal kit)

From `C:/Users/arkvi/Documents/CLAUDE/APP_MAKER/legal-kit`: change `apps/guild.json`, then there
`python -I build.py guild && python -I install.py guild`, then `python tools/assets.py` here and deploy.
Sign-up keeps the consent tick box. Consent lives in `users.legal_version`, `legal_accepted_at`, `legal_source`.
Feedback = Prepsto only ("Submit feedback").

## Recorded lessons
`#audio` (Pages/Audio) and the bar on lesson pages (Components/RecordingBar) play the course read aloud, from the private Cloudflare bucket `yourupskill-voice`.
The paywall (server_code/Recordings.py) is ALWAYS up, also before a Stripe key exists: only the free sample plays without a purchase. App Secret `voice_key`.
Shared files: edit them in APP_MAKER/new-dawn/kit/voice and run `voice_rollout.py apply`, not here. `recordings_data.py` is generated. After changing course text: course-voice/run.py, media/voice/voice_r2.py upload, `voice_rollout.py data`.
Test: `python tools/testing/test_recordings.py`.

## First principles
`#principles` (Pages/Principles) and the strip on lesson pages (Components/PrincipleStrip): the few principles of this field, the rule sold in place of each, a sorting drill, and which principle every lesson trains.
Texts: APP_MAKER/principles/content/cafguide.json, never `content_principles.py` (generated). Shared files: APP_MAKER/principles/kit. Every text there is also recorded, so after a change follow the steps at the top of APP_MAKER/principles/rollout.py.
A new lesson needs a line under `pages`. Test: `python tools/testing/test_principles.py`.
