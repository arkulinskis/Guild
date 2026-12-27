# CardCare: keeping the cards right. Error reports from learners, the French version of each card, and tips from members.
# Learners only ever send a card and one of a few fixed reasons (no text box, on purpose: nobody can type something that
# should not be here). French texts and tips stay invisible until an admin approves them. The admin pages are #care.
import json
import re
from datetime import timedelta

import anvil.server
import anvil.tables as tables
import anvil.tables.query as q
from anvil.tables import app_tables

from . import QuizService as Q
from . import tipcheck

REASONS = {"wrong": "The answer is wrong", "old": "It has changed since", "unclear": "Hard to understand", "typo": "A spelling mistake",
           "french": "The French doesn't match"}
REPORTS_A_DAY, GUEST_REPORTS, OPEN_MAX = 40, 10, 1000   # a member's a day, a guest's per visit, open ones in all
GUEST_COUNT = "card_reports_sent"                       # anvil.server.session
PENDING_MAX, TIPS_SHOWN = 3, 200                        # tips one member may have waiting; approved tips on the page
FR_MAX = 2000                                           # characters of one French field
IMPORT_MAX = 500                                        # cards in one French import
SETTING_UP = {"ok": False, "waiting": True, "error": "This is still being set up. Please try again later."}


# ---------------------------------------------------------------- error reports
def report(user, card, reason=None, lang=None):
    """Save one report. The same person and card again only adds the reason, so a second tap never makes a second report."""
    if not Q._has("card_reports"):
        return SETTING_UP
    reason = reason if reason in REASONS else None
    member = None if Q._is_guest(user) else user
    sent = {}
    if member is not None:
        mine = list(app_tables.card_reports.search(user=member, question=card, status="open"))
        if mine:
            if reason:
                mine[0].update(reason=reason)
            return {"ok": True}
        since = Q._now() - timedelta(days=1)
        if len(app_tables.card_reports.search(user=member, created=q.greater_than(since))) >= REPORTS_A_DAY:
            return {"ok": False, "error": "That's a lot of reports for one day, thank you. Please send more tomorrow."}
    else:
        sent = dict(anvil.server.session.get(GUEST_COUNT) or {})
        if card.get_id() in sent:
            row = app_tables.card_reports.get_by_id(sent[card.get_id()])
            if row is not None and reason and row["status"] == "open":
                row.update(reason=reason)
            return {"ok": True}
        if len(sent) >= GUEST_REPORTS:
            return {"ok": False, "error": "Thank you. A guest can report %d cards in one visit." % GUEST_REPORTS}
    if len(app_tables.card_reports.search(status="open")) >= OPEN_MAX:
        return {"ok": False, "error": "There are many reports waiting right now. Please try again in a few days."}
    qz = card["quiz"]
    row = app_tables.card_reports.add_row(
        user=member, question=card, reason=reason, lang="fr" if lang == "fr" else "en", status="open", created=Q._now(),
        source=(qz["source"] or "") if qz else "", snapshot={"text": card["text"], "answer": card["answer"] or ""})
    if member is None:
        sent[card.get_id()] = row.get_id()
        Q._keep(GUEST_COUNT, sent)
    return {"ok": True}


def _report(user, card_id, reason, lang):
    card = app_tables.questions.get_by_id(card_id) if isinstance(card_id, str) and len(card_id) <= 60 else None
    if card is None:
        return {"ok": False, "error": "That card was not found."}
    return report(user, card, reason, lang)


@anvil.server.callable(require_user=True)
@tables.in_transaction
def report_card(card_id, reason=None, lang=None):
    user = Q._user()
    Q._lock(user)
    return _report(user, card_id, reason, lang)


@anvil.server.callable
def guest_report_card(card_id, reason=None, lang=None):
    return _report(Q._guest(), card_id, reason, lang)


def _card_out(card):
    qz = card["quiz"]
    col = qz["collection"] if qz else None
    return {"id": card.get_id(), "text": card["text"], "answer": card["answer"] or "", "explanation": card["explanation"] or "",
            "concept": card["concept"] or "", "part_id": qz.get_id() if qz else None, "part": qz["title"] if qz else "",
            "module": col["title"] if col else "", "number": (col["position"] or 0) if col else 0,
            "source": qz["source"] if qz and str(qz["source"] or "").startswith("http") else ""}


def _reports():
    if not Q._has("card_reports"):
        return dict(SETTING_UP, reports=[])
    groups: dict = {}
    for row in app_tables.card_reports.search(tables.order_by("created", ascending=False), status="open"):
        card = row["question"]
        key = card.get_id() if card is not None else row.get_id()
        g = groups.get(key)
        if g is None:
            snap = row["snapshot"] or {}
            groups[key] = {"key": key, "card": _card_out(card) if card is not None else None, "count": 0, "reasons": {},
                               "latest": Q._iso(row["created"]), "was": snap,
                               "changed": card is not None and (card["text"] != snap.get("text") or (card["answer"] or "") != snap.get("answer"))}
        g = groups[key]
        g["count"] += 1
        label = REASONS.get(row["reason"], "No reason given")
        g["reasons"][label] = g["reasons"].get(label, 0) + 1
        if len(groups) >= 200:
            break
    out = sorted(groups.values(), key=lambda g: (-g["count"], g["latest"]))
    return {"ok": True, "reports": out}


@tables.in_transaction
def _close_reports(key, status):
    if status not in ("fixed", "kept"):
        raise ValueError("Please choose fixed or kept.")
    card = app_tables.questions.get_by_id(key) if key else None
    rows = list(app_tables.card_reports.search(question=card, status="open")) if card is not None else []
    if not rows and key:
        one = app_tables.card_reports.get_by_id(key)
        rows = [one] if one is not None else []
    for row in rows:
        row.update(status=status, resolved_at=Q._now())
    return {"closed": len(rows)}


# ---------------------------------------------------------------- French beside English
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
NAME = re.compile(r"\b[A-Z][A-Z0-9&-]+\b")
SAID = re.compile(r"\bSaid: [^.]*")  # how a word sounds, written in capitals: no abbreviations
# Abbreviations that are different words in French, so they are not reported as missing.
FR_FORMS = {"CAF": "FAC", "RCN": "MRC", "CA": "AC", "RCAF": "ARC", "DND": "MDN", "BMQ": "QMB", "BMOQ": "QMBO", "CFLRS": "ELRFC",
            "NCM": "MR", "NDA": "LDN", "CDS": "CEMD", "NATO": "OTAN", "UN": "ONU", "NORAD": "NORAD", "CFB": "BFC", "RMC": "CMR"}


def _numbers(text):
    """Numbers as they compare in both languages: 1,000 and 1 000 are the same, and so are 2.5 and 2,5."""
    text = re.sub(r"(?<=\d)[\s\u00a0\u202f,](?=\d{3}\b)", "", str(text or ""))
    return sorted(n.replace(",", ".") for n in NUMBER.findall(text))


def parity(en, fr):
    """What to look at when the two versions of a card are side by side: [sentences]. A hint for a person, not a verdict."""
    out = []
    e, f = " ".join(en), " ".join(fr)
    a, b = _numbers(e), _numbers(f)
    if a != b:
        gone, extra = [n for n in a if a.count(n) > b.count(n)], [n for n in b if b.count(n) > a.count(n)]
        out.append("Numbers differ: " + "; ".join(x for x in (
            "only in English " + ", ".join(sorted(set(gone))) if gone else "", "only in French " + ", ".join(sorted(set(extra))) if extra else "") if x))
    names_fr = set(NAME.findall(f))
    missing = [n for n in dict.fromkeys(NAME.findall(SAID.sub("", e))) if n not in names_fr and FR_FORMS.get(n) not in names_fr]
    if missing:
        out.append("Abbreviations not found in French: " + ", ".join(missing[:8]))
    for i, what in ((0, "question"), (1, "answer"), (2, "explanation")):
        if en[i].strip() and not fr[i].strip():
            out.append("No French %s" % what)
    if len(f) and len(e) and not 0.6 <= len(f) / float(len(e)) <= 2.2:
        out.append("One version is much longer than the other")
    return out


def _texts(row):
    return [row["text"] or "", row["answer"] or "", row["explanation"] or ""]


def _french_status(card, row):
    """(status, things to look at): none, draft, stale (the English changed after it was approved) or approved."""
    if row is None:
        return "none", []
    notes = parity(_texts(card), _texts(row))
    if row["en_stamp"] != Q.en_stamp(card):
        return "stale", ["The English card changed after this was written"] + notes
    return row["status"], notes


def _fr_rows():
    out = {}
    for r in app_tables.card_fr.search():
        if r["question"] is not None:
            out[r["question"].get_id()] = r
    return out


def _french(module=None, show="all"):
    if not Q._has("card_fr"):
        return dict(SETTING_UP, modules=[], cards=[])
    rows, mods, cards, by_module = _fr_rows(), [], [], {}
    for row in rows.values():
        qz = row["question"]["quiz"]
        if qz is not None and qz["collection"] is not None:
            by_module.setdefault(qz["collection"].get_id(), []).append(row)
    for col in app_tables.collections.search(tables.order_by("position")):
        m: dict = {"id": col.get_id(), "title": col["title"], "number": col["position"] or 0, "total": 0, "none": 0, "draft": 0, "stale": 0,
             "approved": 0, "check": 0}
        for qz in app_tables.quizzes.search(tables.order_by("position"), collection=col):
            if module != col.get_id():  # only the module that is open needs its cards read one by one
                m["total"] += qz["card_count"] or 0
                continue
            for card in app_tables.questions.search(tables.order_by("position"), quiz=qz):
                row = rows.get(card.get_id())
                status, notes = _french_status(card, row)
                m["total"] += 1
                m[status] += 1
                m["check"] += 1 if notes else 0
                if show in ("all", status) or (show == "check" and notes):
                    cards.append(dict(_card_out(card), status=status, notes=notes, origin=row["origin"] if row else None,
                                      fr={"text": row["text"] or "", "answer": row["answer"] or "", "explanation": row["explanation"] or ""} if row else None))
        if module != col.get_id():
            mine = by_module.get(col.get_id(), [])
            for r in mine:
                status, notes = _french_status(r["question"], r)
                m[status] += 1
                m["check"] += 1 if notes else 0
            m["none"] = max(0, m["total"] - len(mine))
        mods.append(m)
    return {"modules": mods, "cards": cards}


def _fr_field(fields, key, label, required=False):
    v = str((fields or {}).get(key) or "").strip()
    if required and not v:
        raise ValueError("%s is needed." % label)
    if len(v) > FR_MAX:
        raise ValueError("%s is too long (%d characters at most)." % (label, FR_MAX))
    return v


@tables.in_transaction
def _save_french(admin, card_id, fields, origin="person", approve=False):
    card = app_tables.questions.get_by_id(card_id) if isinstance(card_id, str) and card_id else None
    if card is None:
        raise ValueError("That card was not found.")
    values: dict = dict(text=_fr_field(fields, "text", "The question in French", True), answer=_fr_field(fields, "answer", "The answer in French", True),
                  explanation=_fr_field(fields, "explanation", "The explanation in French"), en_stamp=Q.en_stamp(card), updated=Q._now(), by=admin,
                  status="approved" if approve else "draft", origin=origin)
    Q._lock(admin)  # two saves for the same card at once: one after the other
    row = app_tables.card_fr.get(question=card)
    if row is None:
        app_tables.card_fr.add_row(question=card, **values)
    else:
        row.update(**values)
    return {"status": values["status"], "notes": parity(_texts(card), [values["text"], values["answer"], values["explanation"]])}


def _unapprove(card_id):
    card = app_tables.questions.get_by_id(card_id) if card_id else None
    row = app_tables.card_fr.get(question=card) if card is not None else None
    if row is None:
        raise ValueError("That card has no French version.")
    row.update(status="draft", updated=Q._now())
    return {"status": "draft"}


def _export_french(module):
    """The module's cards without French, ready for a translator (a person or a tool) to fill in."""
    data = _french(module, "none")
    return {"text": json.dumps({"note": "Fill in fr_text, fr_answer and fr_explanation. Keep the ids. Everything comes back as a draft.",
                                "cards": [{"id": c["id"], "text": c["text"], "answer": c["answer"], "explanation": c["explanation"],
                                           "fr_text": "", "fr_answer": "", "fr_explanation": ""} for c in data["cards"]]}, ensure_ascii=False, indent=1),
            "count": len(data["cards"])}


def _import_french(admin, text, machine):
    try:
        data = json.loads(str(text or "")[:4000000])
        items = data["cards"] if isinstance(data, dict) else data
        assert isinstance(items, list)
    except (ValueError, KeyError, AssertionError):
        raise ValueError("That isn't a file from \"Cards without French\".")
    n, skipped = 0, 0
    for it in items[:IMPORT_MAX]:
        fields = {k: it.get("fr_" + k) for k in ("text", "answer", "explanation")} if isinstance(it, dict) else {}
        if not str(fields.get("text") or "").strip() or not str(fields.get("answer") or "").strip():
            skipped += 1
            continue
        row = app_tables.card_fr.get(question=app_tables.questions.get_by_id(str(it.get("id"))[:60]))
        if row is not None and row["status"] == "approved":  # never over something a person approved
            skipped += 1
            continue
        _save_french(admin, str(it.get("id"))[:60], fields, "machine" if machine else "person")
        n += 1
    return {"saved": n, "skipped": skipped + max(0, len(items) - IMPORT_MAX)}


# ---------------------------------------------------------------- tips from members
@anvil.server.callable
def tips_page():
    """Approved tips, without a name. Tips the app's makers wrote are in the page itself (facts.py), labelled as such."""
    if not Q._has("tips"):
        return {"ok": True, "tips": [], "open": False}
    rows = app_tables.tips.search(tables.order_by("reviewed", ascending=False), status="approved")
    return {"ok": True, "open": True, "tips": [{"text": r["text"], "category": r["category"]} for r in rows[:TIPS_SHOWN]]}


@anvil.server.callable(require_user=True)
@tables.in_transaction
def tip_suggest(text, category):
    user = Q._user()
    if not Q._has("tips"):
        return SETTING_UP
    text = " ".join(str(text or "")[:tipcheck.MAX * 4].split())
    found = tipcheck.problems(text)
    if found:
        return {"ok": False, "error": found[0]}
    if category not in dict(tipcheck.CATEGORIES):
        return {"ok": False, "error": "Please choose what the tip is about."}
    Q._lock(user)
    mine = list(app_tables.tips.search(user=user, status="waiting"))
    if len(mine) >= PENDING_MAX:
        return {"ok": False, "error": "You have %d tips waiting to be read. Please wait for those first." % PENDING_MAX}
    if any(r["text"] == text for r in app_tables.tips.search(user=user)):
        return {"ok": False, "error": "You sent this tip already. Thank you."}
    app_tables.tips.add_row(user=user, text=text, category=category, status="waiting", created=Q._now())
    return {"ok": True, "waiting": len(mine) + 1}


def _tips():
    if not Q._has("tips"):
        return dict(SETTING_UP, tips=[])
    names = dict(tipcheck.CATEGORIES)
    return {"tips": [{"id": r.get_id(), "text": r["text"], "category": names.get(r["category"], ""), "status": r["status"],
                      "created": Q._iso(r["created"])}
                     for s in ("waiting", "approved") for r in app_tables.tips.search(tables.order_by("created"), status=s)[:TIPS_SHOWN]]}


def _set_tip(tip_id, status):
    row = app_tables.tips.get_by_id(tip_id) if tip_id else None
    if row is None:
        raise ValueError("That tip was not found.")
    if status == "delete":
        row.delete()
    elif status in ("approved", "declined"):
        row.update(status=status, reviewed=Q._now())
    else:
        raise ValueError("Please choose approve or decline.")
    return {"status": status}


# ---------------------------------------------------------------- admin calls (#care)
@anvil.server.callable(require_user=True)
def admin_care():
    """The numbers on the tabs of #care, and on the link in Manage curriculum."""
    Q._require_admin()
    return {"ok": True, "reports": len({r["question"].get_id() if r["question"] is not None else r.get_id()
                                        for r in app_tables.card_reports.search(status="open")}) if Q._has("card_reports") else 0,
            "tips": len(app_tables.tips.search(status="waiting")) if Q._has("tips") else 0,
            "drafts": len(app_tables.card_fr.search(status="draft")) if Q._has("card_fr") else 0}


@anvil.server.callable(require_user=True)
def admin_reports():
    return Q._admin_call(_reports)


@anvil.server.callable(require_user=True)
def admin_report_close(key, status):
    return Q._admin_call(_close_reports, key, status)


@anvil.server.callable(require_user=True)
def admin_french(module=None, show="all"):
    return Q._admin_call(_french, module, show)


@anvil.server.callable(require_user=True)
def admin_french_save(card_id, fields, approve=False):
    return Q._admin_call(lambda: _save_french(Q._user(), card_id, fields, "person", bool(approve)))


@anvil.server.callable(require_user=True)
def admin_french_unapprove(card_id):
    return Q._admin_call(_unapprove, card_id)


@anvil.server.callable(require_user=True)
def admin_french_export(module):
    return Q._admin_call(_export_french, module)


@anvil.server.callable(require_user=True)
def admin_french_import(text, machine=True):
    return Q._admin_call(lambda: _import_french(Q._user(), text, bool(machine)))


@anvil.server.callable(require_user=True)
def admin_tips():
    return Q._admin_call(_tips)


@anvil.server.callable(require_user=True)
def admin_tip_set(tip_id, status):
    return Q._admin_call(_set_tip, tip_id, status)
