import io
import json
import urllib.error
from pathlib import Path

import pytest

from dsa_notes.catalogue import load_catalogue
from dsa_notes.llm import LLMClient, LLMError
from dsa_notes.match import MatchError, parse_match_response, saved_match_for
from dsa_notes.state import get_match, load_state, save_match


class FakeResponse:
    def __init__(self, body: dict):
        self._body = json.dumps(body).encode()

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_llm_chat_sends_request_and_returns_content(monkeypatch):
    captured = {}

    def fake_urlopen(req, timeout=120):
        captured["url"] = req.full_url
        captured["headers"] = {k.lower(): v for k, v in req.header_items()}
        captured["body"] = json.loads(req.data.decode())
        return FakeResponse({"choices": [{"message": {"content": "hello"}}]})

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    client = LLMClient("https://api.example/v1/", "sk-test", "some-model")
    out = client.chat([{"role": "user", "content": "hi"}], temperature=0.1)
    assert out == "hello"
    assert captured["url"] == "https://api.example/v1/chat/completions"
    assert captured["headers"]["authorization"] == "Bearer sk-test"
    assert captured["body"]["model"] == "some-model"
    assert captured["body"]["temperature"] == 0.1


def test_llm_missing_key_and_http_error(monkeypatch):
    client = LLMClient("https://api.example/v1", "", "m")
    assert not client.configured
    with pytest.raises(LLMError):
        client.chat([{"role": "user", "content": "hi"}])

    def fail(req, timeout=120):
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, io.BytesIO(b"bad key"))

    monkeypatch.setattr(urllib.request, "urlopen", fail)
    client = LLMClient("https://api.example/v1", "sk-test", "m")
    with pytest.raises(LLMError) as exc:
        client.chat([{"role": "user", "content": "hi"}])
    assert "401" in str(exc.value)


def test_parse_match_response_json_pick_and_others():
    problems = load_catalogue()
    text = 'Here you go: {"pick": "binary-search", "others": ["search-in-rotated-sorted-array", "nope", "binary-search"]}'
    result = parse_match_response(text, problems)
    assert [p.slug for p in result] == ["binary-search", "search-in-rotated-sorted-array"]


def test_parse_match_response_number_and_fallback_text():
    problems = load_catalogue()
    result = parse_match_response('{"pick": 1, "others": ["two-sum"]}', problems)
    assert result[0].slug == "two-sum"
    result = parse_match_response("I think this is two-sum for sure.", problems)
    assert result[0].slug == "two-sum"
    with pytest.raises(MatchError):
        parse_match_response("no idea", problems)


def test_state_round_trip(tmp_path: Path):
    state = tmp_path / "state.json"
    assert get_match(state, "2sum.py") is None
    save_match(state, "2sum.py", "two-sum")
    assert get_match(state, "2sum.py") == "two-sum"
    save_match(state, "binarysearch.py", "binary-search")
    assert get_match(state, "2sum.py") == "two-sum"
    assert load_state(state)["matches"]["binarysearch.py"] == "binary-search"

    state.write_text("not json", encoding="utf-8")
    assert load_state(state) == {"matches": {}}

    problems = load_catalogue()
    save_match(state, "2sum.py", "two-sum")
    assert saved_match_for(state, "2sum.py", problems).slug == "two-sum"
    assert saved_match_for(state, "other.py", problems) is None
