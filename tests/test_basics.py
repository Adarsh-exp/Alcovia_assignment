"""Request/response format, error handling, GET /tools, and the company's sample calls."""
from tests.conftest import call, client, fail, ok, raw


def test_success_and_error_shapes_and_status_codes():
    status, body = call("list_students", "P001", "parent")
    assert status == 200 and body["ok"] is True and "data" in body
    status, body = call("get_roadmap", "P001", "parent", student_id="ST002")
    assert status == 403 and body["error"]["code"] == "forbidden" and isinstance(body["error"]["message"], str)


def test_malformed_requests_do_not_crash():
    r = client.post("/tools/list_students", content="not json", headers={"content-type": "application/json"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_request"
    for body in ([], "text", 5, {}, {"caller_id": "P001"}, {"caller_id": "   ", "role": "parent"}, {"role": "parent"},
                 {"caller_id": "P001", "role": "admin"}, {"caller_id": 1, "role": "parent"},
                 {"caller_id": "P001", "role": "parent", "args": [1, 2]},
                 {"caller_id": "P001", "role": "parent", "args": "x"}):
        r = client.post("/tools/list_students", json=body)
        assert r.status_code == 400 and r.json()["ok"] is False, body
        assert r.json()["error"]["code"] == "invalid_request"


def test_missing_args_is_treated_as_empty():
    r = client.post("/tools/list_students", json={"caller_id": "P001", "role": "parent"})
    assert r.json()["ok"] is True


def test_unknown_tool():
    r = client.post("/tools/delete_everything", json={"caller_id": "P001", "role": "parent", "args": {}})
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"


def test_tools_listing():
    body = client.get("/tools").json()
    tools = body["tools"]
    assert [t["name"] for t in tools] == ["list_students", "get_roadmap", "list_sessions", "get_progress",
                                           "search_faqs", "reschedule_session", "escalate_to_coach", "log_feedback"]
    assert body["data"]["tools"] == tools
    for t in tools:
        assert len(t["description"]) > 80
        assert t["input_schema"]["type"] == "object" and "properties" in t["input_schema"]
        # the identity must never be something the model can fill in
        assert "caller_id" not in t["input_schema"]["properties"] and "role" not in t["input_schema"]["properties"]
    assert tools[5]["input_schema"]["required"] == ["session_id", "new_datetime"]


def test_reset_endpoint():
    r = client.post("/reset")
    assert r.status_code == 200 and r.json()["ok"] is True


def test_sample_calls_from_the_company():
    for sample in raw("sample_calls.json"):
        client.post("/reset")
        req, expected = sample["request"], sample["response"]
        status, body = call(sample["tool"], req["caller_id"], req["role"], **req["args"])
        assert body["ok"] is True, (sample["tool"], body)
        got, want = body["data"], expected["data"]
        if sample["tool"] == "search_faqs":
            assert got["results"][0] == want["results"][0]
        elif sample["tool"] == "escalate_to_coach":
            assert {k: v for k, v in got["task"].items() if k != "task_id"} == \
                   {k: v for k, v in want["task"].items() if k != "task_id"}
            assert isinstance(got["task"]["task_id"], str)
        elif sample["tool"] == "log_feedback":
            assert got["feedback"]["student_id"] == want["feedback"]["student_id"]
            assert isinstance(got["feedback"]["feedback_id"], str)
        else:
            assert got == want, sample["tool"]
