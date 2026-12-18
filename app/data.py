"""Loads the JSON files, cleans the messy parts, and keeps everything in memory.
reset() puts everything back to the original state and empties the action log."""
import json
from pathlib import Path

from app.utils import parse_datetime, parse_messy_date

BASE = Path(__file__).resolve().parent.parent
DATA_DIR = BASE / "data"
LOG_FILE = BASE / "actions_log.jsonl"

# The whole "database" lives in this dict. reset() refills it.
db = {}


def read_json(name):
    with open(DATA_DIR / name, encoding="utf-8") as f:
        return json.load(f)


def clean_name(name):
    """' aarav khanna' -> 'Aarav Khanna' (trim spaces, capitalise words that start lowercase)."""
    words = name.split()
    fixed = [w.capitalize() if w[0].islower() else w for w in words]
    return " ".join(fixed)


def load_students():
    students = {}
    for s in read_json("students.json"):
        s["name"] = clean_name(s["name"])
        students[s["student_id"]] = s
    return students


def load_sessions():
    sessions = {}
    for s in read_json("sessions.json"):
        if s["session_id"] in sessions:
            continue  # S057 appears twice in the file; keep the first copy only
        s["start_dt"] = parse_datetime(s["start"])  # handles the '...Z' (UTC) ones too
        sessions[s["session_id"]] = s
    return sessions


def load_progress_logs():
    logs = []
    for entry in read_json("progress_logs.json"):
        entry["student_id"] = entry["student_id"].strip().upper()  # 'st003' -> 'ST003'
        entry["date_obj"] = parse_messy_date(entry["date"])         # '17/12/2026' -> a real date
        entry["date"] = entry["date_obj"].isoformat()
        logs.append(entry)
    return logs


def reset():
    """Restore the original dataset and clear the action log."""
    db.clear()
    db["now"] = parse_datetime(read_json("meta.json")["now"])
    db["students"] = load_students()
    db["parents"] = {p["parent_id"]: p for p in read_json("parents.json")}
    db["coaches"] = {c["coach_id"]: c for c in read_json("coaches.json")}
    db["roadmaps"] = {r["student_id"]: r for r in read_json("roadmaps.json")}
    db["sessions"] = load_sessions()
    db["progress"] = load_progress_logs()
    db["faqs"] = read_json("faqs.json")
    db["tasks"] = []        # created by escalate_to_coach
    db["feedback"] = []     # created by log_feedback
    db["reschedules"] = []  # one item per successful reschedule (used for the monthly limit)
    open(LOG_FILE, "w").close()  # empty the log file


def append_action_log(tool, caller, args, result):
    """Every successful action is added as one line of JSON."""
    line = {
        "time": db["now"].isoformat(),  # 'now' from meta.json, not the system clock
        "tool": tool,
        "caller_id": caller["id"],
        "role": caller["role"],
        "args": args,
        "result": result,
    }
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(line) + "\n")
