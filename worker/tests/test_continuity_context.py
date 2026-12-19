from worker.continuity_context import load_continuity_context


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class FakeSession:
    def __init__(self, memories, decisions):
        self.responses = [FakeResponse(memories), FakeResponse(decisions)]
        self.calls = []

    def get(self, url, params, timeout):
        self.calls.append((url, params, timeout))
        return self.responses.pop(0)


def test_context_loads_only_requested_agent_and_preserves_sources():
    session = FakeSession(
        [{"agent": "NOVA", "category": "project", "content": "Compiler stays independent.",
          "source_ref": "chat:one/msg:2"}],
        [{"agent": "NOVA", "title": "Keep parser separate", "rationale": "Avoid coupling.",
          "source_ref": "chat:one/msg:8"}],
    )

    context = load_continuity_context("https://relay.example/", "NOVA", session)

    assert "NOVA" in context
    assert "Compiler stays independent." in context
    assert "Keep parser separate" in context
    assert "chat:one/msg:2" in context
    assert all(call[1] == {"agent": "NOVA"} for call in session.calls)
    assert all(call[0].startswith("https://relay.example/continuity/") for call in session.calls)


def test_context_is_bounded():
    session = FakeSession(
        [{"category": "working", "content": "x" * 10000}],
        [],
    )
    context = load_continuity_context("http://localhost:8787", "NOVAOS", session)
    assert len(context) <= 6000


def test_unknown_agent_is_rejected_before_network_access():
    session = FakeSession([], [])
    try:
        load_continuity_context("http://localhost:8787", "OTHER", session)
    except ValueError as exc:
        assert "Unknown agent" in str(exc)
    else:
        raise AssertionError("Unknown agent should be rejected.")
    assert session.calls == []
