"""ALL permission rules live in this file. Every tool asks this file before touching a student.

Rules:
  teen   -> only themselves (caller_id is the student id)
  parent -> only the students listed for them
  coach  -> only the students assigned to them
"""
from app.data import db
from app.errors import ToolError


def check_caller(caller):
    """The caller must really exist in the role they claim (P001 cannot be a 'coach')."""
    who, role = caller["id"], caller["role"]
    table = {"teen": "students", "parent": "parents", "coach": "coaches"}[role]
    if who not in db[table]:
        raise ToolError("forbidden", "Unknown caller for this role.")


def can_access(caller, student):
    role, who = caller["role"], caller["id"]
    if role == "teen":
        return who == student["student_id"]
    if role == "parent":
        return who in student["parent_ids"]
    if role == "coach":
        return who == student["coach_id"]
    return False


def students_for(caller):
    """All students this caller may act for, sorted by id."""
    mine = [s for s in db["students"].values() if can_access(caller, s)]
    return sorted(mine, key=lambda s: s["student_id"])


def get_student_or_fail(caller, student_id):
    """Return the student if the caller may see it; otherwise raise not_found / forbidden."""
    student = db["students"].get(student_id)
    if student is None:
        raise ToolError("not_found", f"No student with id {student_id}.")
    if not can_access(caller, student):
        raise ToolError("forbidden", "You are not allowed to access this student.")
    return student
