"""search_faqs: right answer first, newest version wins, no guessing."""
from tests.conftest import fail, ok


def results(query, caller="ST004", role="teen"):
    return ok("search_faqs", caller, role, query=query)["results"]


def test_sample_query():
    assert results("how long is a mentor session")[0]["faq_id"] == "F004"


def test_conflicting_reschedule_faqs_newest_wins():
    r = results("How do I reschedule a session?")
    assert r[0]["faq_id"] == "F017" and "12 hours" in r[0]["answer"]
    assert "F002" not in [x["faq_id"] for x in r]       # the old 24-hour answer must not appear


def test_conflicting_refund_faqs_newest_wins():
    r = results("what is the refund policy")
    assert r[0]["faq_id"] == "F018"
    assert "F003" not in [x["faq_id"] for x in r]
    assert results("can I get my money refunded")[0]["faq_id"] == "F018"


def test_other_topics_find_the_right_entry():
    cases = {
        "is there a winter break": "F016",
        "when are workshops held": "F009",
        "sibling discount": "F015",
        "how do I contact my coach": "F006",
        "can the programme be paused": "F011",
        "does alcovia help with university applications": "F024",
        "what payment methods are accepted": "F014",
        "what happens if I miss a session": "F005",
        "do students get a certificate": "F023",
    }
    for query, faq_id in cases.items():
        assert results(query)[0]["faq_id"] == faq_id, query


def test_unrelated_question_returns_nothing_not_a_guess():
    for q in ("what is the weather in Paris", "how do I bake a cake", "who won the cricket match"):
        data = ok("search_faqs", "ST004", "teen", query=q)
        assert data["results"] == [] and "note" in data


def test_one_weak_word_is_not_enough():
    assert results("session") == []


def test_bad_queries():
    fail("search_faqs", "ST004", "teen", "invalid_request")
    fail("search_faqs", "ST004", "teen", "invalid_request", query="")
    fail("search_faqs", "ST004", "teen", "invalid_request", query="   ")
    fail("search_faqs", "ST004", "teen", "invalid_request", query=42)
    fail("search_faqs", "ST004", "teen", "invalid_request", query="x" * 301)


def test_result_shape():
    assert set(results("refund")[0]) == {"faq_id", "question", "answer", "updated_at"}   # no 'audience' etc.


def test_plural_short_word_stemming():
    # 'fees' -> 'fee' should match F015 ('programme fee')
    r = results("sibling fees")
    assert r and r[0]["faq_id"] == "F015"
