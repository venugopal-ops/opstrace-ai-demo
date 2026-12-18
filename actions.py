"""
OpsTrace AI - action records (Step 10c)

Keeps the actions people create for business opportunities: create, check, save, load, back up
and reset. Rules: docs/DESIGN.md sections 9.3.3 and 11.3.

Records only: no screen code, no business calculations, and it never reads the lending data, the
detector, the estimates or any answer key. Realised measurement lives in realised.py.

Status moves Proposed -> Approved -> Implemented (one step at a time, or one step back) and only
a user changes it. "Realised" is never a status (DESIGN.md 11.3 rule 1).

Storage: state/actions.json, ignored by Git. Every save writes a temporary file first and then
replaces the old file in one step. A damaged file is never overwritten, and reset renames the
file to a dated backup instead of deleting it. Every function takes an optional file path, so the
checks can work in a temporary folder and never touch the real file. The environment setting
OPSTRACE_ACTIONS_FILE, when present, names a different file (used only by the browser-test preview);
without it the file is state/actions.json.

All data is synthetic: owners should be roles or fictional names, never real personal details.
"""

import json
import os
import re
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STATE_DIR = ROOT / "state"
ACTIONS_FILE = Path(os.environ.get("OPSTRACE_ACTIONS_FILE") or STATE_DIR / "actions.json")   # setting: test file
FILE_VERSION = 1

PROPOSED, APPROVED, IMPLEMENTED = "Proposed", "Approved", "Implemented"
STATUSES = (PROPOSED, APPROVED, IMPLEMENTED)              # "Realised" is deliberately not a status
DATA_END = date(2026, 11, 22)                            # end of the data used for detection (11.3 rule 3)

DESCRIPTION_LIMITS = (5, 300)
OWNER_LIMITS = (2, 60)
NOTES_MAX = 500
FIELDS = {"id", "opportunity", "title", "description", "owner", "notes", "status", "created", "approved",
          "implemented", "history"}


class ActionError(Exception):
    """A request that breaks a rule (the message says which, in plain English)."""


class ActionsFileError(Exception):
    """The actions file exists but cannot be read safely; it must not be overwritten."""


# =============================================================================
# CHECKS
# =============================================================================

def _text(value, name, low, high):
    value = (value or "").strip()
    if not low <= len(value) <= high:
        raise ActionError(f"{name} must be {low}-{high} characters (got {len(value)}).")
    return value


def check_owner(owner):
    owner = _text(owner, "Owner", *OWNER_LIMITS)
    if "@" in owner or re.search(r"\d{7,}", owner.replace(" ", "").replace("-", "")):
        raise ActionError("Owner looks like an e-mail address or phone number. Use a role or a fictional name.")
    return owner


def check_description(description):
    return _text(description, "Description", *DESCRIPTION_LIMITS)


def check_notes(notes):
    notes = (notes or "").strip()
    if len(notes) > NOTES_MAX:
        raise ActionError(f"Notes must be at most {NOTES_MAX} characters (got {len(notes)}).")
    return notes


def check_implementation_date(day, today=None):
    """After 22 Nov 2026 (DESIGN.md 11.3 rule 3) and not later than today (it has already happened).
    today defaults to the computer's current date, read each time (never a fixed date)."""
    today = today or date.today()
    if not isinstance(day, date):
        raise ActionError("An implementation date is required.")
    if isinstance(day, datetime):
        day = day.date()
    if day <= DATA_END:
        raise ActionError(f"The implementation date must be after {DATA_END:%d %b %Y} (the end of the data used "
                          f"for detection).")
    if day > today:
        raise ActionError(f"The implementation date cannot be in the future (today is {today:%d %b %Y}).")
    return day


def _check_record(a):
    """Re-check a stored record (used before every save and after every load)."""
    if set(a) != FIELDS:
        raise ActionError(f"Action record has the wrong fields: {sorted(set(a) ^ FIELDS)}")
    if not isinstance(a["id"], int) or a["id"] < 1:
        raise ActionError("Action number must be a positive whole number.")
    if a["status"] not in STATUSES:
        raise ActionError(f"Unknown status {a['status']!r}; allowed: {', '.join(STATUSES)}.")
    check_description(a["description"])
    check_owner(a["owner"])
    check_notes(a["notes"])
    opp = a["opportunity"]
    if not (isinstance(opp, dict) and isinstance(opp.get("measure"), str)
            and (opp.get("segment") is None or (isinstance(opp["segment"], list) and len(opp["segment"]) == 2))):
        raise ActionError("Action is not linked to a valid opportunity.")
    date.fromisoformat(a["created"])
    if (a["approved"] is not None) != (a["status"] in (APPROVED, IMPLEMENTED)):
        raise ActionError(f"Action #{a['id']}: the approved date does not match its status.")
    if (a["implemented"] is not None) != (a["status"] == IMPLEMENTED):
        raise ActionError(f"Action #{a['id']}: the implemented date does not match its status.")
    if a["approved"]:
        date.fromisoformat(a["approved"])
    if a["implemented"] and date.fromisoformat(a["implemented"]) <= DATA_END:
        raise ActionError(f"Action #{a['id']}: the implementation date must be after {DATA_END:%d %b %Y}.")
    if not isinstance(a["history"], list):
        raise ActionError(f"Action #{a['id']}: history must be a list.")


# =============================================================================
# LOAD AND SAVE
# =============================================================================

def load(path=ACTIONS_FILE):
    """The saved actions. A missing file means "no actions yet" (nothing is created).
    A damaged file raises ActionsFileError naming the problem."""
    path = Path(path)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))      # also accepts a Notepad "BOM" marker
        if not isinstance(data, dict) or data.get("version") != FILE_VERSION or not isinstance(data.get("actions"), list):
            raise ActionError("the file does not have the expected layout")
        for a in data["actions"]:
            if not isinstance(a, dict):
                raise ActionError("an action record is not a record")
            _check_record(a)
        if len({a["id"] for a in data["actions"]}) != len(data["actions"]):
            raise ActionError("two actions have the same number")
        return data["actions"]
    except (ValueError, ActionError, TypeError, KeyError) as error:
        raise ActionsFileError(f"The actions file {path.name} is damaged and was not changed: {error}. "
                               f"Restore a backup or use Reset (which keeps this file as a backup).") from error


def save(actions, path=ACTIONS_FILE):
    """Save all actions safely: check every record, refuse to replace a damaged file, write a
    temporary file, then swap it in one step (an interrupted save leaves the old file intact)."""
    path = Path(path)
    for a in actions:
        _check_record(a)
    if path.exists():
        load(path)                                           # raises ActionsFileError if damaged: never overwrite it
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    with open(temp, "w", encoding="utf-8") as f:
        json.dump({"version": FILE_VERSION, "actions": actions}, f, indent=2, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, path)
    return path


# =============================================================================
# CHANGES (each returns a new list; nothing is changed in place)
# =============================================================================

def _find(actions, action_id):
    for a in actions:
        if a["id"] == action_id:
            return a
    raise ActionError(f"There is no action #{action_id}.")


def _replace(actions, new):
    return [new if a["id"] == new["id"] else a for a in actions]


def _history(a, step, today):
    return a["history"] + [f"{today:%d %b %Y}: {step}"]


def create(actions, opportunity_key, title, description, owner, notes="", today=None):
    """A new action linked to one opportunity (measure + slice), starting as Proposed."""
    today = today or date.today()
    measure, segment = opportunity_key
    new = {"id": max((a["id"] for a in actions), default=0) + 1,
           "opportunity": {"measure": measure, "segment": list(segment) if segment else None},
           "title": str(title), "description": check_description(description), "owner": check_owner(owner),
           "notes": check_notes(notes), "status": PROPOSED, "created": today.isoformat(), "approved": None,
           "implemented": None, "history": [f"{today:%d %b %Y}: created as {PROPOSED}"]}
    _check_record(new)
    return actions + [new]


def approve(actions, action_id, today=None):
    """Proposed -> Approved (records the approved date)."""
    today = today or date.today()
    a = _find(actions, action_id)
    if a["status"] != PROPOSED:
        raise ActionError(f"Action #{action_id} is {a['status']}; only a Proposed action can be approved.")
    return _replace(actions, dict(a, status=APPROVED, approved=today.isoformat(),
                                  history=_history(a, f"{PROPOSED} → {APPROVED}", today)))


def implement(actions, action_id, implemented_on, today=None):
    """Approved -> Implemented, with a date after 22 Nov 2026 and not in the future."""
    today = today or date.today()
    a = _find(actions, action_id)
    if a["status"] != APPROVED:
        raise ActionError(f"Action #{action_id} is {a['status']}; only an Approved action can be marked implemented.")
    day = check_implementation_date(implemented_on, today)
    return _replace(actions, dict(a, status=IMPLEMENTED, implemented=day.isoformat(),
                                  history=_history(a, f"{APPROVED} → {IMPLEMENTED} (implemented {day:%d %b %Y})",
                                                   today)))


def move_back(actions, action_id, today=None):
    """One step back: Implemented -> Approved (clears the implemented date) or
    Approved -> Proposed (clears the approved date). Proposed cannot go back."""
    today = today or date.today()
    a = _find(actions, action_id)
    if a["status"] == IMPLEMENTED:
        return _replace(actions, dict(a, status=APPROVED, implemented=None,
                                      history=_history(a, f"{IMPLEMENTED} → {APPROVED} (moved back)", today)))
    if a["status"] == APPROVED:
        return _replace(actions, dict(a, status=PROPOSED, approved=None,
                                      history=_history(a, f"{APPROVED} → {PROPOSED} (moved back)", today)))
    raise ActionError(f"Action #{action_id} is {PROPOSED}; there is no earlier step.")


def edit_notes(actions, action_id, notes):
    a = _find(actions, action_id)
    return _replace(actions, dict(a, notes=check_notes(notes)))


def opportunity_key(action):
    """The linked opportunity in the same form as findings.problem_key: (measure, slice or None)."""
    opp = action["opportunity"]
    return opp["measure"], (tuple(opp["segment"]) if opp["segment"] else None)


def counts(actions):
    """Number of actions in each status (counts only, never sums of estimates)."""
    return {s: sum(a["status"] == s for a in actions) for s in STATUSES}


# =============================================================================
# BACKUP AND RESET
# =============================================================================

def backup_bytes(path=ACTIONS_FILE):
    """The file's exact contents, for the page's "Download backup" button (b"" when there is no file)."""
    path = Path(path)
    return path.read_bytes() if path.exists() else b""


def reset(path=ACTIONS_FILE, now=None):
    """Rename the actions file to a dated backup (never deletes, never overwrites an existing
    backup). Returns the backup's path, or None when there was no file."""
    path = Path(path)
    if not path.exists():
        return None
    stamp = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
    backup = path.with_name(f"actions_backup_{stamp}.json")
    n = 1
    while backup.exists():
        backup = path.with_name(f"actions_backup_{stamp}_{n}.json")
        n += 1
    os.rename(path, backup)                                  # rename refuses to replace an existing file on Windows
    return backup
