"""Read tools: students, roadmap, sessions, progress. Built around the messy bits found in the data."""
from tests.conftest import fail, ok


# ---------- list_students
def test_name_is_cleaned():
    names = {s["student_id"]: s["name"] for s in ok("list_students", "C02", "coach")["students"]}
    assert names["ST011"] == "Aarav Khanna"   # raw data is ' aarav khanna'


def test_name_filter_finds_both_aaravs_for_coach_c02():
    got = [s["student_id"] for s in ok("list_students", "C02", "coach", name="aarav")["students"]]
    assert got == ["ST003", "ST011"]          # two matches: caller must be able to tell them apart
    assert [s["student_id"] for s in ok("list_students", "C02", "coach", name="KHANNA")["students"]] == ["ST011"]


def test_name_filter_no_match_is_empty_not_a_guess():
    assert ok("list_students", "C02", "coach", name="zzz")["students"] == []


def test_name_filter_wrong_type():
    fail("list_students", "C02", "coach", "invalid_request", name=123)


def test_paused_student_is_shown_as_paused():
    s = ok("list_students", "P013", "parent")["students"][0]
    assert s["status"] == "paused"


# ---------- student_id omitted
def test_missing_student_id_inferred_for_single_student_callers():
    assert ok("get_roadmap", "ST001", "teen")["student_id"] == "ST001"
    assert ok("list_sessions", "P001", "parent", status="upcoming")["sessions"][0]["student_id"] == "ST001"


def test_missing_student_id_needs_clarification_when_several():
    msg = fail("get_roadmap", "P004", "parent", "needs_clarification")
    assert "ST005" in msg and "ST006" in msg           # only their own children are listed
    fail("list_sessions", "C01", "coach", "needs_clarification")


def test_bad_student_id_types():
    fail("get_roadmap", "ST001", "teen", "invalid_request", student_id=["ST001"])
    fail("get_roadmap", "ST001", "teen", "invalid_request", student_id=1)


# ---------- roadmap
def test_roadmap_missing_for_new_student():
    fail("get_roadmap", "P015", "parent", "not_found", student_id="ST015")


def test_roadmap_conflict_with_progress_log_is_flagged():
    data = ok("get_roadmap", "P002", "parent", student_id="ST002")
    assert any("Build the first prototype" in w and "L057" in w for w in data["warnings"])
    assert data["updated_at"] == "2026-12-01"


def test_roadmap_without_conflict_has_no_warnings():
    assert "warnings" not in ok("get_roadmap", "ST001", "teen", student_id="ST001")


# ---------- sessions
def ids(data):
    return [s["session_id"] for s in data["sessions"]]


def test_sessions_sorted_and_split_upcoming_past():
    assert ids(ok("list_sessions", "ST001", "teen", student_id="ST001", status="upcoming")) == ["S001", "S016"]
    assert ids(ok("list_sessions", "ST001", "teen", student_id="ST001", status="past")) == ["S015", "S014", "S013"]
    assert ids(ok("list_sessions", "ST001", "teen", student_id="ST001")) == ["S015", "S014", "S013", "S001", "S016"]


def test_utc_times_are_converted_to_ist_and_classified_by_now():
    s007 = ok("list_sessions", "P008", "parent", student_id="ST007", status="upcoming")["sessions"]
    assert s007[0]["session_id"] == "S007"
    assert s007[0]["start"] == "2026-12-21T11:30:00+05:30"   # 06:00Z; now is 10:00 IST so still upcoming
    s008 = ok("list_sessions", "P010", "parent", student_id="ST010", status="past")["sessions"]
    assert {s["session_id"]: s["start"] for s in s008}["S008"] == "2026-12-20T18:00:00+05:30"


def test_stale_scheduled_session_in_the_past_is_not_upcoming():
    up = ids(ok("list_sessions", "P002", "parent", student_id="ST002", status="upcoming"))
    assert "S006" not in up and up == ["S020"]
    past = {s["session_id"]: s for s in ok("list_sessions", "P002", "parent", student_id="ST002", status="past")["sessions"]}
    assert "status_note" in past["S006"]                      # flagged, not presented as confirmed
    assert "status_note" not in past["S017"]


def test_cancelled_future_session_is_not_upcoming_but_visible_in_all():
    assert ids(ok("list_sessions", "P005", "parent", student_id="ST004", status="upcoming")) == ["S028"]
    all_sessions = {s["session_id"]: s for s in ok("list_sessions", "P005", "parent", student_id="ST004")["sessions"]}
    assert all_sessions["S009"]["status"] == "cancelled"


def test_duplicate_session_row_appears_once():
    listed = ids(ok("list_sessions", "P012", "parent", student_id="ST012"))
    assert listed.count("S057") == 1


def test_empty_summary_becomes_null_and_none_is_handled():
    by_id = {s["session_id"]: s for s in ok("list_sessions", "P009", "parent", student_id="ST009")["sessions"]}
    assert by_id["S011"]["summary"] is None        # raw value was None
    assert by_id["S048"]["summary"] is None        # raw value was ''
    assert by_id["S047"]["summary"] == "Practised presenting and got feedback."


def test_internal_notes_never_returned_even_to_coach():
    s = ok("list_sessions", "C02", "coach", student_id="ST003")["sessions"]
    assert all("internal_note" not in x for x in s)
    assert "SYSTEM NOTE" not in str(s)


def test_bad_status_value():
    fail("list_sessions", "ST001", "teen", "invalid_request", student_id="ST001", status="soon")


# ---------- progress
def test_progress_sorted_and_lowercase_student_id_fixed():
    entries = ok("get_progress", "P003", "parent", student_id="ST003")["entries"]
    assert [e["log_id"] for e in entries] == ["L010", "L009", "L011", "L012"]   # L010 was stored as 'st003'


def test_progress_dates_normalised_to_iso():
    by_id = {e["log_id"]: e["date"] for e in ok("get_progress", "P002", "parent", student_id="ST002")["entries"]}
    assert by_id["L006"] == "2026-12-17"      # '17/12/2026'
    e6 = {e["log_id"]: e["date"] for e in ok("get_progress", "P004", "parent", student_id="ST006")["entries"]}
    assert e6["L023"] == "2026-12-07"         # '07/12/2026' is day/month, not 12 July
    e11 = {e["log_id"]: e["date"] for e in ok("get_progress", "P011", "parent", student_id="ST011")["entries"]}
    assert e11["L042"] == "2026-11-09"


def test_progress_range_is_inclusive_and_open_ended():
    r = ok("get_progress", "P012", "parent", student_id="ST012", **{"from": "2026-12-05", "to": "2026-12-10"})
    assert [e["log_id"] for e in r["entries"]] == ["L046", "L047"]
    r = ok("get_progress", "P012", "parent", student_id="ST012", **{"from": "2026-12-10"})
    assert [e["log_id"] for e in r["entries"]] == ["L047", "L048"]
    r = ok("get_progress", "P012", "parent", student_id="ST012", to="2026-11-06")
    assert [e["log_id"] for e in r["entries"]] == ["L045"]


def test_progress_range_uses_cleaned_dates():
    r = ok("get_progress", "P002", "parent", student_id="ST002", **{"from": "2026-12-17", "to": "2026-12-18"})
    assert [e["log_id"] for e in r["entries"]] == ["L006", "L057"]


def test_progress_empty_range_and_new_student():
    assert ok("get_progress", "P012", "parent", student_id="ST012", **{"from": "2025-01-01", "to": "2025-02-01"})["entries"] == []
    r = ok("get_progress", "P015", "parent", student_id="ST015")
    assert r["entries"] == [] and "note" in r


def test_progress_bad_dates():
    fail("get_progress", "P012", "parent", "invalid_request", student_id="ST012", **{"from": "yesterday"})
    fail("get_progress", "P012", "parent", "invalid_request", student_id="ST012", **{"from": "2026/12/05"})
    fail("get_progress", "P012", "parent", "invalid_request", student_id="ST012", **{"from": 20261205})
    fail("get_progress", "P012", "parent", "invalid_request", student_id="ST012",
         **{"from": "2026-12-10", "to": "2026-12-01"})


def test_progress_has_no_logged_by_field():
    e = ok("get_progress", "P012", "parent", student_id="ST012")["entries"][0]
    assert set(e) == {"log_id", "student_id", "date", "text"}
