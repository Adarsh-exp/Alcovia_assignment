"""What GET /tools returns. These descriptions are written for the AI model that will read them."""

STUDENT_ID = {
    "type": "string",
    "description": "Student id like 'ST001'. Get it from list_students. Optional ONLY if the caller "
                   "has exactly one student; otherwise the tool returns needs_clarification.",
}

TOOL_SPECS = [
    {
        "name": "list_students",
        "description": (
            "List the students the current caller is allowed to act for (a teen sees only themself, "
            "a parent sees their children, a coach sees their assigned students). Call this FIRST "
            "when you need a student_id, or when the user mentions a student by name. Never returns "
            "students the caller cannot access, so an empty list means 'no such student for you'. "
            "Name filter is a case-insensitive match and may return several students; if more than one "
            "matches, ask the user which one they mean."
        ),
        "input_schema": {"type": "object", "properties": {
            "name": {"type": "string", "description": "Optional. Full or partial name to filter by."}}},
    },
    {
        "name": "get_roadmap",
        "description": (
            "Get a student's goals and milestones (status: done, in_progress or not_started, with due dates). "
            "Use for 'what is left on the roadmap?'. 'updated_at' says how fresh the roadmap is. If a "
            "'warnings' list is present, the data conflicts with other records: tell the user and do "
            "not present the roadmap as certain. A not_found error means no roadmap exists yet."
        ),
        "input_schema": {"type": "object", "properties": {"student_id": STUDENT_ID}},
    },
    {
        "name": "list_sessions",
        "description": (
            "List a student's mentor sessions sorted by start time (earliest first), with session_id, "
            "mentor, start time (IST), status and a summary for the family. Use for 'when is my next "
            "session?'. status='upcoming' = still-scheduled sessions from now on; 'past' = sessions whose "
            "time has passed; omit for all (includes cancelled). A 'status_note' means the status is "
            "stale and it is unknown whether the session happened. You need the session_id from here "
            "before calling reschedule_session."
        ),
        "input_schema": {"type": "object", "properties": {
            "student_id": STUDENT_ID,
            "status": {"type": "string", "enum": ["upcoming", "past"],
                       "description": "Optional. Omit to get all sessions."}}},
    },
    {
        "name": "get_progress",
        "description": (
            "Get dated progress entries written by coaches for a student, earliest first. Optionally "
            "limit to a date range (both ends inclusive). An empty list means nothing was logged in that "
            "range; do not invent progress."
        ),
        "input_schema": {"type": "object", "properties": {
            "student_id": STUDENT_ID,
            "from": {"type": "string", "description": "Optional start date, YYYY-MM-DD."},
            "to": {"type": "string", "description": "Optional end date, YYYY-MM-DD."}}},
    },
    {
        "name": "search_faqs",
        "description": (
            "Search the programme FAQs (fees, refunds, rescheduling rules, session length, workshops, "
            "winter break, etc.) with a plain-language question. Returns the best match first, using only "
            "the most recent version of each answer. Only answer from these results. An empty results "
            "list means the FAQs do not cover it: say so instead of guessing. Does not need a student_id."
        ),
        "input_schema": {"type": "object", "required": ["query"], "properties": {
            "query": {"type": "string", "description": "The question in the user's words."}}},
    },
    {
        "name": "reschedule_session",
        "description": (
            "ACTION: move one scheduled session to a new time. This really changes a family's schedule, so "
            "only call it after the user has clearly asked for a specific new date and time; never guess a "
            "time. Rules: the session must be scheduled and at least 12 hours away; the new time must be at "
            "least 12 hours from now, must not fall in the winter break (30 Dec - 3 Jan) and must not clash "
            "with another of the student's sessions; each student may reschedule at most 3 sessions a month; "
            "paused students cannot reschedule. On invalid_request, read the message and explain it to the "
            "user; do not retry with a different time unless the user asks."
        ),
        "input_schema": {"type": "object", "required": ["session_id", "new_datetime"], "properties": {
            "session_id": {"type": "string", "description": "Like 'S005'. Get it from list_sessions."},
            "new_datetime": {"type": "string",
                             "description": "Full date and time, ISO 8601, e.g. 2026-12-28T17:30:00+05:30. "
                                            "If no timezone is given, IST is assumed."}}},
    },
    {
        "name": "escalate_to_coach",
        "description": (
            "ACTION: create a task for the student's coach when a human needs to step in (change of mentor, "
            "a complaint, a concern the assistant cannot resolve, a request outside the tools). Nothing is "
            "sent to anyone yet; the coach sees it as a task. Calling again with the same reason and summary "
            "returns the existing task (already_exists=true) instead of making a second one. Write the "
            "summary so the coach understands it without reading the chat."
        ),
        "input_schema": {"type": "object", "required": ["reason", "summary"], "properties": {
            "student_id": STUDENT_ID,
            "reason": {"type": "string",
                       "description": "Short snake_case label, e.g. mentor_change, complaint, progress_concern, "
                                      "payment_query, schedule_problem, other."},
            "summary": {"type": "string",
                        "description": "What the user asked or reported, in 1-3 plain sentences."}}},
    },
    {
        "name": "log_feedback",
        "description": (
            "ACTION: record feedback or a complaint about the programme, a session or a workshop, exactly as "
            "the user said it. Use this for opinions the user wants recorded; use escalate_to_coach instead "
            "if the user needs someone to act or reply. Nothing is sent to anyone."
        ),
        "input_schema": {"type": "object", "required": ["text"], "properties": {
            "student_id": STUDENT_ID,
            "text": {"type": "string", "description": "The feedback, in the user's own words."}}},
    },
]

ERROR_HELP = (
    "Errors come back as {ok:false, error:{code, message}}. forbidden = this caller may not do/see this "
    "(never try to work around it); not_found = that id or data does not exist; invalid_request = a "
    "missing/bad argument or a programme rule blocks the action (the message says which); "
    "needs_clarification = ask the user which student/option they mean."
)
