"""The web server. Routes: POST /tools/<name>, GET /tools, POST /reset.

Note: the tool functions are plain (not async) and run without awaiting anything, so only one
request changes the data at a time. Run with ONE worker (the default) so state is not split."""
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse

from app import data
from app.access import check_caller
from app.errors import ToolError
from app.tool_specs import ERROR_HELP, TOOL_SPECS
from app.tools import TOOLS

app = FastAPI(title="Alcovia assistant tools")
data.reset()  # load the dataset when the server starts

HTTP_STATUS = {"invalid_request": 400, "forbidden": 403, "not_found": 404, "needs_clarification": 422}
ROLES = ("teen", "parent", "coach")


def error_reply(code, message, status=None):
    return JSONResponse({"ok": False, "error": {"code": code, "message": message}},
                        status_code=status or HTTP_STATUS[code])


@app.get("/", response_class=HTMLResponse)
def ui():
    return Path(__file__).with_name("ui.html").read_text(encoding="utf-8")


@app.get("/tools")
def get_tools():
    # 'tools' is given both at the top level and inside 'data', so either reading style works.
    return {"ok": True, "tools": TOOL_SPECS, "error_help": ERROR_HELP,
            "data": {"tools": TOOL_SPECS, "error_help": ERROR_HELP}}


@app.post("/reset")
def reset():
    data.reset()
    return {"ok": True, "data": {"message": "Dataset restored and action log cleared."}}


@app.post("/tools/{tool_name}")
async def call_tool(tool_name: str, request: Request):
    tool = TOOLS.get(tool_name)
    if tool is None:
        return error_reply("not_found", f"Unknown tool '{tool_name}'.")

    try:
        body = await request.json()
    except Exception:
        return error_reply("invalid_request", "Request body must be valid JSON.")
    if not isinstance(body, dict):
        return error_reply("invalid_request", "Request body must be a JSON object.")

    caller_id, role, args = body.get("caller_id"), body.get("role"), body.get("args", {})
    if args is None:
        args = {}
    if not isinstance(caller_id, str) or not caller_id.strip():
        return error_reply("invalid_request", "'caller_id' is required.")
    if role not in ROLES:
        return error_reply("invalid_request", "'role' must be one of: teen, parent, coach.")
    if not isinstance(args, dict):
        return error_reply("invalid_request", "'args' must be a JSON object.")

    caller = {"id": caller_id, "role": role}
    try:
        check_caller(caller)
        return {"ok": True, "data": tool(caller, args)}
    except ToolError as e:
        return error_reply(e.code, e.message)
    except Exception:
        # A bug must never crash the server or leak details. (Code set is closed, so use invalid_request.)
        return error_reply("invalid_request", "Unexpected error while handling this request.", status=500)
