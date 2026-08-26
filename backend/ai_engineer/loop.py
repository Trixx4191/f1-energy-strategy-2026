"""
AI Engineer tool-calling loop.

Orchestrates a multi-turn conversation where the model can call the tools
in ai_engineer.tools to ground its answer in verified computed metrics.
The loop code is written against a minimal Protocol (`LLMClient`) that
matches the shape of Anthropic's real SDK response objects (attribute
access: .content, .stop_reason, block.type/.text/.id/.name/.input) —
so the exact same loop runs against the real `anthropic` SDK or a
scripted mock. This is what makes the orchestration logic testable
without a live API key: see backend/tests/test_ai_engineer_loop.py,
which exercises single-turn answers, multi-tool-call turns, the turn
cap, and cache hits, all against a mock client.

To run this for real: `pip install anthropic`, set ANTHROPIC_API_KEY,
and pass `AnthropicSDKClient()` (below) as the client. Model string is
configurable — defaults to "claude-sonnet-4-6" per Anthropic's current
guidance for server-side API calls; check docs.claude.com if calling
this after a while, model strings change.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Protocol

from backend.ai_engineer.cache import CacheBackend, InMemoryCache, make_cache_key
from backend.ai_engineer.tools import TOOL_SCHEMAS, dispatch_tool
from backend.schema.models import Session

SYSTEM_PROMPT = """You are an AI race engineer assistant for the Telemetry Analysis Engine.

You have access to tools that return VERIFIED, ALREADY-COMPUTED metrics from
the telemetry pipeline. You do NOT have access to raw telemetry and must
never guess or fabricate a number — every specific figure in your answer
(a time, a percentage, a speed, a confidence score) must come from a tool
result you actually called.

Every tool result includes a confidence score for its findings — reflect
that honestly in your answer (e.g. "with moderate confidence" for anything
below ~0.6) rather than stating everything with the same certainty.

If a tool result contains an "error" key, don't retry the same call with
the same arguments — either try different arguments (e.g. a different lap
number) or explain to the user what's missing.

Keep answers concise and engineer-to-engineer: lead with the finding, cite
the specific numbers, then the recommendation if relevant. This is for
someone who already knows racing — skip basic explanations unless asked."""

MAX_TOOL_TURNS = 6


@dataclass
class ContentBlock:
    type: str
    text: str | None = None
    id: str | None = None
    name: str | None = None
    input: dict | None = None


@dataclass
class LLMResponse:
    content: list[ContentBlock]
    stop_reason: str


class LLMClient(Protocol):
    def create_message(self, messages: list[dict], system: str, tools: list[dict], model: str) -> LLMResponse: ...


class AnthropicSDKClient:
    """Real client — wraps the `anthropic` package. Not exercised by tests
    (needs a live API key + network); the loop logic itself is fully
    tested against MockLLMClient instead."""

    def __init__(self, api_key: str | None = None):
        import anthropic  # imported lazily so this module doesn't hard-require the package

        self._client = anthropic.Anthropic(api_key=api_key)

    def create_message(self, messages, system, tools, model) -> LLMResponse:
        resp = self._client.messages.create(
            model=model, max_tokens=1024, system=system, messages=messages, tools=tools,
        )
        blocks = [
            ContentBlock(type=b.type, text=getattr(b, "text", None), id=getattr(b, "id", None),
                         name=getattr(b, "name", None), input=getattr(b, "input", None))
            for b in resp.content
        ]
        return LLMResponse(content=blocks, stop_reason=resp.stop_reason)


@dataclass
class AIEngineerResult:
    answer: str
    tool_calls_made: list[dict] = field(default_factory=list)
    cached: bool = False
    turns_used: int = 0
    hit_turn_limit: bool = False


def run_ai_engineer_query(
    session: Session,
    question: str,
    client: LLMClient,
    cache: CacheBackend | None = None,
    model: str = "claude-sonnet-4-6",
    max_tool_turns: int = MAX_TOOL_TURNS,
) -> AIEngineerResult:
    cache = cache if cache is not None else InMemoryCache()
    cache_key = make_cache_key(session, question)

    cached_raw = cache.get(cache_key)
    if cached_raw is not None:
        cached_data = json.loads(cached_raw)
        return AIEngineerResult(answer=cached_data["answer"], cached=True, tool_calls_made=cached_data.get("tool_calls_made", []))

    messages: list[dict] = [{"role": "user", "content": question}]
    tool_calls_made: list[dict] = []

    for turn in range(1, max_tool_turns + 1):
        response = client.create_message(messages=messages, system=SYSTEM_PROMPT, tools=TOOL_SCHEMAS, model=model)

        if response.stop_reason != "tool_use":
            final_text = "".join(b.text or "" for b in response.content if b.type == "text")
            result = AIEngineerResult(answer=final_text, tool_calls_made=tool_calls_made, turns_used=turn)
            cache.set(cache_key, json.dumps({"answer": final_text, "tool_calls_made": tool_calls_made}))
            return result

        # model wants to call tool(s): append its turn, run tools, append results
        assistant_content = [
            {"type": b.type, "text": b.text} if b.type == "text"
            else {"type": "tool_use", "id": b.id, "name": b.name, "input": b.input}
            for b in response.content
        ]
        messages.append({"role": "assistant", "content": assistant_content})

        tool_result_blocks = []
        for b in response.content:
            if b.type != "tool_use":
                continue
            result = dispatch_tool(b.name, b.input or {}, session)
            tool_calls_made.append({"tool": b.name, "input": b.input, "result_had_error": "error" in result})
            tool_result_blocks.append({
                "type": "tool_result",
                "tool_use_id": b.id,
                "content": json.dumps(result),
            })
        messages.append({"role": "user", "content": tool_result_blocks})

    # exceeded max turns without a final answer
    return AIEngineerResult(
        answer="I wasn't able to finish reasoning about this within the allotted tool-call budget — try a more specific question.",
        tool_calls_made=tool_calls_made,
        turns_used=max_tool_turns,
        hit_turn_limit=True,
    )
