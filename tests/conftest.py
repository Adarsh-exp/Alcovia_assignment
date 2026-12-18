import json
import warnings

import pytest

warnings.filterwarnings("ignore")
from fastapi.testclient import TestClient  # noqa: E402

from app import data  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app)


@pytest.fixture(autouse=True)
def fresh_data():
    """Every test starts from the original dataset and an empty action log."""
    client.post("/reset")


def call(tool, caller_id, role, **args):
    """Call a tool and return (http_status, json_body)."""
    r = client.post(f"/tools/{tool}", json={"caller_id": caller_id, "role": role, "args": args})
    return r.status_code, r.json()


def ok(tool, caller_id, role, **args):
    status, body = call(tool, caller_id, role, **args)
    assert body["ok"] is True, body
    return body["data"]


def fail(tool, caller_id, role, code, **args):
    """Expect an error with this exact code; return the message."""
    status, body = call(tool, caller_id, role, **args)
    assert body["ok"] is False, f"expected failure but got {body}"
    assert body["error"]["code"] == code, body
    return body["error"]["message"]


def log_lines():
    with open(data.LOG_FILE) as f:
        return [json.loads(line) for line in f if line.strip()]


def raw(name):
    with open(data.DATA_DIR / name) as f:
        return json.load(f)
