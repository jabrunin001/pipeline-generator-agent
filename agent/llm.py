"""Thin wrapper over the Anthropic client so the loop can be tested with a fake."""
from __future__ import annotations

import anthropic


class AnthropicLLM:
    def __init__(self, client=None):
        self._client = client or anthropic.Anthropic()

    def create(self, **kwargs):
        return self._client.messages.create(**kwargs)
