from agent.llm import AnthropicLLM


class _FakeMessages:
    def __init__(self):
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return "MESSAGE"


class _FakeClient:
    def __init__(self):
        self.messages = _FakeMessages()


def test_create_delegates_to_client():
    fake = _FakeClient()
    llm = AnthropicLLM(client=fake)
    out = llm.create(model="claude-sonnet-5", max_tokens=10, messages=[])
    assert out == "MESSAGE"
    assert fake.messages.calls[0]["model"] == "claude-sonnet-5"
