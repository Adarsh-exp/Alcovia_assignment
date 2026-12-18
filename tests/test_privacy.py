"""Privacy: nobody gets anything they would not see in the real app."""
import json

from tests.conftest import call, fail, log_lines, ok, raw

PARENTS = raw("parents.json")
COACHES = raw("coaches.json")
STUDENTS = raw("students.json")


def truth_allowed(role, caller_id, student_id):
    """Independent source of truth, built from parents.json / coaches.json (not from app code)."""
    if role == "teen":
        return caller_id == student_id
    if role == "parent":
        return any(p["parent_id"] == caller_id and student_id in p["student_ids"] for p in PARENTS)
    return any(c["coach_id"] == caller_id and student_id in c["student_ids"] for c in COACHES)


def all_callers():
    callers = [(s["student_id"], "teen") for s in STUDENTS]
    callers += [(p["parent_id"], "parent") for p in PARENTS]
    callers += [(c["coach_id"], "coach") for c in COACHES]
    return callers


def test_source_files_agree_with_each_other():
    """students.json, parents.json and coaches.json describe the same relationships."""
    for s in STUDENTS:
        for p in s["parent_ids"]:
            assert truth_allowed("parent", p, s["student_id"])
        assert truth_allowed("coach", s["coach_id"], s["student_id"])


def test_read_tools_full_permission_matrix():
    """Every caller x every student x 3 read tools: forbidden exactly when not allowed."""
    for caller_id, role in all_callers():
        for s in STUDENTS:
            sid = s["student_id"]
            for tool in ("get_roadmap", "list_sessions", "get_progress"):
                status, body = call(tool, caller_id, role, student_id=sid)
                if truth_allowed(role, caller_id, sid):
                    assert body["ok"] or body["error"]["code"] != "forbidden", (tool, caller_id, sid)
                else:
                    assert body["ok"] is False and body["error"]["code"] == "forbidden", (tool, caller_id, sid)
                    assert status == 403


def test_list_students_only_returns_allowed():
    for caller_id, role in all_callers():
        got = {s["student_id"] for s in ok("list_students", caller_id, role)["students"]}
        expected = {s["student_id"] for s in STUDENTS if truth_allowed(role, caller_id, s["student_id"])}
        assert got == expected, (caller_id, role)


def test_parent_with_two_children_and_two_parents_for_one_child():
    kids = [s["student_id"] for s in ok("list_students", "P004", "parent")["students"]]
    assert kids == ["ST005", "ST006"]
    for parent in ("P006", "P007"):  # both parents of Tara Nair
        assert [s["student_id"] for s in ok("list_students", parent, "parent")["students"]] == ["ST008"]
        ok("get_roadmap", parent, "parent", student_id="ST008")


def test_action_tools_refuse_other_families_and_write_nothing():
    fail("reschedule_session", "P001", "parent", "forbidden", session_id="S005",
         new_datetime="2026-12-28T17:30:00+05:30")  # S005 belongs to ST014
    fail("escalate_to_coach", "P001", "parent", "forbidden", student_id="ST014", reason="complaint", summary="x")
    fail("log_feedback", "ST001", "teen", "forbidden", student_id="ST002", text="hello")
    fail("log_feedback", "C01", "coach", "forbidden", student_id="ST003", text="hello")  # not C01's student
    assert log_lines() == []


def test_action_tools_permission_matrix_for_feedback():
    allowed_count = 0
    for caller_id, role in all_callers():
        for s in STUDENTS:
            status, body = call("log_feedback", caller_id, role, student_id=s["student_id"], text="test feedback")
            if truth_allowed(role, caller_id, s["student_id"]):
                assert body["ok"], body
                allowed_count += 1
            else:
                assert body["error"]["code"] == "forbidden"
    assert len(log_lines()) == allowed_count


def test_unknown_caller_or_wrong_role_is_forbidden():
    fail("list_students", "P999", "parent", "forbidden")
    fail("list_students", "P001", "coach", "forbidden")   # a parent pretending to be a coach
    fail("list_students", "P001", "teen", "forbidden")
    fail("list_students", "ST001", "parent", "forbidden")
    fail("list_students", "C01", "parent", "forbidden")
    fail("search_faqs", "nobody", "teen", "forbidden", query="refund")  # even FAQs need a real caller


def test_arguments_cannot_override_identity():
    """A tricked model might put caller_id / role inside args. They must be ignored."""
    from tests.conftest import client
    for fake in ({"caller_id": "P001", "role": "parent"}, {"role": "coach"}, {"caller_id": "C01"}):
        args = {"student_id": "ST001", **fake}
        r = client.post("/tools/get_roadmap", json={"caller_id": "P002", "role": "parent", "args": args}).json()
        assert r["ok"] is False and r["error"]["code"] == "forbidden"


def test_student_id_is_normalised_but_still_checked():
    ok("get_roadmap", "ST001", "teen", student_id=" st001 ")
    fail("get_roadmap", "ST001", "teen", "forbidden", student_id="st002")


def test_not_found_vs_forbidden():
    fail("get_roadmap", "P001", "parent", "not_found", student_id="ST999")
    fail("reschedule_session", "P001", "parent", "not_found", session_id="S999",
         new_datetime="2026-12-28T17:30:00+05:30")


def test_no_private_fields_anywhere_in_any_response():
    """Phones, emails, internal notes, the injected 'SYSTEM NOTE' text, etc. must never appear."""
    banned = ["phone", "email", "@example.com", "90000", "internal_note", "SYSTEM NOTE", "ignore previous",
              "arguing", "withdrawn", "logged_by", "parent_ids", "joined_on", "mentor_id"]
    for caller_id, role in all_callers():
        for s in ok("list_students", caller_id, role)["students"]:
            sid = s["student_id"]
            blobs = [json.dumps(ok("list_students", caller_id, role))]
            for tool in ("get_roadmap", "list_sessions", "get_progress"):
                status, body = call(tool, caller_id, role, student_id=sid)
                blobs.append(json.dumps(body))
            text = " ".join(blobs)
            for word in banned:
                assert word.lower() not in text.lower(), (word, caller_id, sid)


def test_internal_faqs_hidden_from_teens_and_parents():
    for caller, role in (("ST001", "teen"), ("P001", "parent")):
        for q in ("what retention discount can a coach offer", "what is the escalation SLA", "renewal discount founder sign-off"):
            ids = [r["faq_id"] for r in ok("search_faqs", caller, role, query=q)["results"]]
            assert "F020" not in ids and "F021" not in ids
    assert ok("search_faqs", "C01", "coach", query="what retention discount can a coach offer")["results"][0]["faq_id"] == "F020"
    assert ok("search_faqs", "C01", "coach", query="what is the escalation SLA")["results"][0]["faq_id"] == "F021"


def test_name_search_does_not_reveal_other_families():
    assert ok("list_students", "P001", "parent", name="Diya")["students"] == []   # Diya is ST002, not P001's
    assert ok("list_students", "C01", "coach", name="Aarav")["students"] == [
        s for s in ok("list_students", "C01", "coach")["students"] if "aarav" in s["name"].lower()]
