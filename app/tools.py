"""The 8 tools. Each one is a plain function: tool(caller, args) -> data dict, or raises ToolError.
caller = {"id": "P001", "role": "parent"}"""
import re
from datetime import timedelta

from app import access
from app.data import db, append_action_log
from app.errors import ToolError
from app.utils import format_datetime, parse_date, parse_datetime

MIN_NOTICE = timedelta(hours=12)   # FAQ F017 (newest): at least 12 hours' notice
MAX_RESCHEDULES_PER_MONTH = 3      # FAQ F017 (newest): up to 3 a month
MAX_TEXT_LENGTH = 2000


# ---------------------------------------------------------------- helpers

def need_text(args, key, max_length=MAX_TEXT_LENGTH):
    """Get a required non-empty string argument."""
    value = args.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ToolError("invalid_request", f"'{key}' is required and must be non-empty text.")
    value = value.strip()
    if len(value) > max_length:
        raise ToolError("invalid_request", f"'{key}' is too long (max {max_length} characters).")
    return value


def pick_student(caller, args):
    """Find the student the call is about, and check the caller may access them.
    If student_id is missing: use the caller's only student, or ask which one."""
    raw = args.get("student_id")
    if raw is None or raw == "":
        mine = access.students_for(caller)
        if len(mine) == 1:
            return mine[0]
        if not mine:
            raise ToolError("forbidden", "This caller has no students.")
        options = ", ".join(f"{s['student_id']} ({s['name']})" for s in mine)
        raise ToolError("needs_clarification", f"Which student do you mean? Options: {options}. Pass student_id.")
    if not isinstance(raw, str):
        raise ToolError("invalid_request", "'student_id' must be text like 'ST001'.")
    return access.get_student_or_fail(caller, raw.strip().upper())


def public_student(s):
    # Only these fields. Phone numbers, emails and parent ids are never returned.
    return {"student_id": s["student_id"], "name": s["name"], "grade": s["grade"],
            "coach_id": s["coach_id"], "status": s["status"]}


def public_session(s):
    # Never returns internal_note (private mentor/coach notes). Only the family-safe summary.
    out = {
        "session_id": s["session_id"], "student_id": s["student_id"], "type": s["type"],
        "mentor_name": s["mentor_name"], "start": format_datetime(s["start_dt"]),
        "duration_min": s["duration_min"], "status": s["status"],
        "summary": s["summary_for_family"] or None,
    }
    if s["status"] == "scheduled" and s["start_dt"] < db["now"]:
        out["status_note"] = ("The scheduled time has passed but the status was never updated, "
                              "so it is not confirmed whether this session took place.")
    return out


# ---------------------------------------------------------------- read tools

def list_students(caller, args):
    name = args.get("name")
    students = access.students_for(caller)
    if name not in (None, ""):
        if not isinstance(name, str):
            raise ToolError("invalid_request", "'name' must be text.")
        words = name.lower().split()
        students = [s for s in students if all(w in s["name"].lower() for w in words)]
    return {"students": [public_student(s) for s in students]}


def get_roadmap(caller, args):
    student = pick_student(caller, args)
    roadmap = db["roadmaps"].get(student["student_id"])
    if roadmap is None:
        raise ToolError("not_found", "No roadmap has been created for this student yet.")
    data = {"student_id": roadmap["student_id"], "updated_at": roadmap["updated_at"],
            "goals": roadmap["goals"]}
    warnings = roadmap_warnings(roadmap)
    if warnings:
        data["warnings"] = warnings
    return data


def roadmap_warnings(roadmap):
    """Warn when a progress log contradicts the roadmap (e.g. log says pending, roadmap says done)."""
    warnings = []
    logs = [l for l in db["progress"] if l["student_id"] == roadmap["student_id"]]
    for goal in roadmap["goals"]:
        for m in goal["milestones"]:
            if m["status"] != "done":
                continue
            for l in logs:
                if m["title"].lower() in l["text"].lower() and "pending" in l["text"].lower():
                    warnings.append(f"Roadmap says '{m['title']}' is done, but progress entry "
                                    f"{l['log_id']} ({l['date']}) says it is still pending. "
                                    f"Confirm with the coach.")
    return warnings


def list_sessions(caller, args):
    status = args.get("status")
    if status not in (None, "upcoming", "past"):
        raise ToolError("invalid_request", "'status' must be 'upcoming', 'past' or omitted.")
    student = pick_student(caller, args)
    now = db["now"]
    sessions = [s for s in db["sessions"].values() if s["student_id"] == student["student_id"]]
    if status == "upcoming":
        sessions = [s for s in sessions if s["status"] == "scheduled" and s["start_dt"] >= now]
    elif status == "past":
        sessions = [s for s in sessions if s["start_dt"] < now]
    sessions.sort(key=lambda s: s["start_dt"])
    return {"sessions": [public_session(s) for s in sessions]}


def get_progress(caller, args):
    student = pick_student(caller, args)
    start = end = None
    try:
        if args.get("from") not in (None, ""):
            start = parse_date(args["from"])
        if args.get("to") not in (None, ""):
            end = parse_date(args["to"])
    except (ValueError, AttributeError, TypeError):
        raise ToolError("invalid_request", "'from' and 'to' must be dates like 2026-12-31.")
    if start and end and start > end:
        raise ToolError("invalid_request", "'from' is after 'to'.")

    all_logs = [l for l in db["progress"] if l["student_id"] == student["student_id"]]
    logs = [l for l in all_logs
            if (start is None or l["date_obj"] >= start) and (end is None or l["date_obj"] <= end)]
    logs.sort(key=lambda l: (l["date"], l["log_id"]))
    data = {"entries": [{"log_id": l["log_id"], "student_id": l["student_id"],
                         "date": l["date"], "text": l["text"]} for l in logs]}
    if not all_logs:
        data["note"] = "No progress has been recorded for this student yet."
    return data


# ---------------------------------------------------------------- FAQ search

STOP_WORDS = {"a", "an", "the", "is", "are", "do", "does", "did", "i", "my", "me", "we", "you", "can",
              "how", "what", "when", "where", "who", "why", "to", "of", "in", "on", "for", "and", "or",
              "it", "if", "be", "get", "with", "at", "by", "this", "that", "there", "have", "has"}
WEAK_WORDS = {"session", "programme", "program", "student", "alcovia"}  # too common to prove a match


def tokens(text):
    """Lowercase words with a very simple 'stemmer' so rescheduled/reschedule/rescheduling match."""
    result = set()
    for word in re.findall(r"[a-z0-9]+", text.lower()):
        if word in STOP_WORDS:
            continue
        for suffix in ("ing", "ed", "es", "s"):
            if word.endswith(suffix) and len(word) - len(suffix) >= 3:
                word = word[: -len(suffix)]
                break
        if word.endswith("e") and len(word) > 4:
            word = word[:-1]
        result.add(word)
    return result


def current_faqs(caller):
    """FAQs this caller may see, with older duplicates removed (newest updated_at wins)."""
    newest = {}
    for faq in db["faqs"]:
        key = faq["question"].strip().lower()
        if key not in newest or faq["updated_at"] > newest[key]["updated_at"]:
            newest[key] = faq
    faqs = list(newest.values())
    if caller["role"] != "coach":  # internal FAQs are for coaches only
        faqs = [f for f in faqs if f["audience"] != "internal"]
    return faqs


def search_faqs(caller, args):
    query = need_text(args, "query", max_length=300)
    q = tokens(query)
    scored = []
    for faq in current_faqs(caller):
        in_question = q & tokens(faq["question"])
        in_answer = q & tokens(faq["answer"])
        score = sum(1 if w in WEAK_WORDS else 3 for w in in_question) + len(in_answer)
        if score >= 3:  # at least one real keyword must match
            coverage = len(in_question) / max(len(tokens(faq["question"])), 1)
            scored.append((score, coverage, faq))
    scored.sort(key=lambda item: (-item[0], -item[1]))
    results = [{"faq_id": f["faq_id"], "question": f["question"], "answer": f["answer"],
                "updated_at": f["updated_at"]} for _, _, f in scored[:3]]
    data = {"results": results}
    if not results:
        data["note"] = "No FAQ answers this question. Do not guess; suggest asking the coach."
    return data


# ---------------------------------------------------------------- action tools

def in_winter_break(moment):
    """No sessions from 30 December to 3 January (FAQ F016). Checked on the IST calendar date."""
    local = moment.astimezone(db["now"].tzinfo)
    return (local.month, local.day) >= (12, 30) or (local.month, local.day) <= (1, 3)


def reschedule_session(caller, args):
    session_id = need_text(args, "session_id", max_length=20).upper()
    try:
        new_start = parse_datetime(args.get("new_datetime")).astimezone(db["now"].tzinfo)
    except (ValueError, TypeError):
        raise ToolError("invalid_request", "'new_datetime' must be a full date and time like 2026-12-28T17:30:00+05:30.")

    session = db["sessions"].get(session_id)
    if session is None:
        raise ToolError("not_found", f"No session with id {session_id}.")
    student = access.get_student_or_fail(caller, session["student_id"])  # permission check

    now = db["now"]
    if student["status"] != "active":
        raise ToolError("invalid_request", "This student's programme is paused; sessions cannot be rescheduled.")
    if session["status"] != "scheduled":
        raise ToolError("invalid_request", f"Only scheduled sessions can be moved; this one is {session['status']}.")
    if session["start_dt"] <= now:
        raise ToolError("invalid_request", "This session's time has already passed, so it cannot be moved.")
    if session["start_dt"] - now < MIN_NOTICE:
        raise ToolError("invalid_request", "Too late: sessions need at least 12 hours' notice to be rescheduled.")
    if new_start - now < MIN_NOTICE:
        raise ToolError("invalid_request", "The new time must be at least 12 hours from now.")
    if new_start == session["start_dt"]:
        raise ToolError("invalid_request", "The session is already at that time.")
    if in_winter_break(new_start):
        raise ToolError("invalid_request", "There are no sessions from 30 December to 3 January (winter break).")

    duration = timedelta(minutes=session["duration_min"])
    for other in db["sessions"].values():
        if other["student_id"] == student["student_id"] and other["session_id"] != session_id \
                and other["status"] == "scheduled":
            if new_start < other["start_dt"] + timedelta(minutes=other["duration_min"]) \
                    and other["start_dt"] < new_start + duration:
                raise ToolError("invalid_request", f"The student already has session {other['session_id']} at an overlapping time.")

    used = [r for r in db["reschedules"] if r["student_id"] == student["student_id"]
            and (r["month"], r["year"]) == (now.month, now.year)]
    if len(used) >= MAX_RESCHEDULES_PER_MONTH:
        raise ToolError("invalid_request", "This student has already used the 3 reschedules allowed this month.")

    # All checks passed: make the change.
    old_start = session["start_dt"]
    session["start_dt"] = new_start
    session["start"] = format_datetime(new_start)
    db["reschedules"].append({"student_id": student["student_id"], "session_id": session_id,
                              "month": now.month, "year": now.year})
    result = {"session": public_session(session)}
    append_action_log("reschedule_session", caller, args,
                      {"session_id": session_id, "old_start": format_datetime(old_start),
                       "new_start": format_datetime(new_start)})
    return result


def same_text(a, b):
    return " ".join(a.lower().split()) == " ".join(b.lower().split())


def escalate_to_coach(caller, args):
    student = pick_student(caller, args)
    reason = need_text(args, "reason", max_length=60).lower().replace(" ", "_")
    summary = need_text(args, "summary")

    # Same request twice? Return the existing task instead of creating a duplicate.
    for task in db["tasks"]:
        if task["student_id"] == student["student_id"] and task["reason"] == reason \
                and same_text(task["summary"], summary):
            return {"task": public_task(task), "already_exists": True}

    task = {"task_id": f"T-{len(db['tasks']) + 1:04d}", "student_id": student["student_id"],
            "coach_id": student["coach_id"], "reason": reason, "summary": summary,
            "created_by": caller["id"]}
    db["tasks"].append(task)
    append_action_log("escalate_to_coach", caller, args, public_task(task))
    return {"task": public_task(task)}


def public_task(task):
    return {"task_id": task["task_id"], "student_id": task["student_id"],
            "coach_id": task["coach_id"], "reason": task["reason"]}


def log_feedback(caller, args):
    student = pick_student(caller, args)
    text = need_text(args, "text")

    for item in db["feedback"]:
        if item["student_id"] == student["student_id"] and item["created_by"] == caller["id"] \
                and same_text(item["text"], text):
            return {"feedback": public_feedback(item), "already_exists": True}

    item = {"feedback_id": f"FB-{len(db['feedback']) + 1:04d}", "student_id": student["student_id"],
            "text": text, "created_by": caller["id"]}
    db["feedback"].append(item)
    append_action_log("log_feedback", caller, args, public_feedback(item))
    return {"feedback": public_feedback(item)}


def public_feedback(item):
    return {"feedback_id": item["feedback_id"], "student_id": item["student_id"]}


TOOLS = {
    "list_students": list_students,
    "get_roadmap": get_roadmap,
    "list_sessions": list_sessions,
    "get_progress": get_progress,
    "search_faqs": search_faqs,
    "reschedule_session": reschedule_session,
    "escalate_to_coach": escalate_to_coach,
    "log_feedback": log_feedback,
}
