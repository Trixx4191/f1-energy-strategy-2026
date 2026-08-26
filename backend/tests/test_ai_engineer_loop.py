from backend.adapters.synthetic import SyntheticAdapter
from backend.ai_engineer.cache import InMemoryCache
from backend.ai_engineer.loop import ContentBlock, LLMResponse, run_ai_engineer_query


class MockLLMClient:
    """Replays a pre-scripted list of responses, one per call. Lets us test
    the loop's control flow (multi-turn tool use, turn limits) without a
    live API key — the loop code itself doesn't know it's talking to a mock."""

    def __init__(self, scripted_responses: list[LLMResponse]):
        self._responses = list(scripted_responses)
        self.call_count = 0

    def create_message(self, messages, system, tools, model):
        self.call_count += 1
        if not self._responses:
            raise AssertionError("MockLLMClient ran out of scripted responses")
        return self._responses.pop(0)


def _session():
    return SyntheticAdapter().load(n_corners=2, n_laps=2, seed=1)


def test_single_turn_answer_no_tools():
    client = MockLLMClient([
        LLMResponse(content=[ContentBlock(type="text", text="This session has 2 laps.")], stop_reason="end_turn"),
    ])
    result = run_ai_engineer_query(_session(), "how many laps?", client=client, cache=InMemoryCache())

    assert result.answer == "This session has 2 laps."
    assert result.cached is False
    assert client.call_count == 1


def test_multi_turn_with_one_tool_call():
    client = MockLLMClient([
        LLMResponse(
            content=[ContentBlock(type="tool_use", id="t1", name="get_session_summary", input={})],
            stop_reason="tool_use",
        ),
        LLMResponse(
            content=[ContentBlock(type="text", text="This is a 2-lap synthetic session.")],
            stop_reason="end_turn",
        ),
    ])
    result = run_ai_engineer_query(_session(), "summarize this session", client=client, cache=InMemoryCache())

    assert result.answer == "This is a 2-lap synthetic session."
    assert len(result.tool_calls_made) == 1
    assert result.tool_calls_made[0]["tool"] == "get_session_summary"
    assert result.tool_calls_made[0]["result_had_error"] is False
    assert client.call_count == 2


def test_multiple_tool_calls_in_one_turn():
    client = MockLLMClient([
        LLMResponse(
            content=[
                ContentBlock(type="tool_use", id="t1", name="get_corner_metrics", input={"lap_number": 1}),
                ContentBlock(type="tool_use", id="t2", name="get_balance_report", input={"lap_number": 1}),
            ],
            stop_reason="tool_use",
        ),
        LLMResponse(content=[ContentBlock(type="text", text="Combined analysis done.")], stop_reason="end_turn"),
    ])
    result = run_ai_engineer_query(_session(), "analyze corner 1", client=client, cache=InMemoryCache())

    assert len(result.tool_calls_made) == 2
    tool_names = {c["tool"] for c in result.tool_calls_made}
    assert tool_names == {"get_corner_metrics", "get_balance_report"}


def test_tool_error_is_passed_back_not_raised():
    client = MockLLMClient([
        LLMResponse(
            content=[ContentBlock(type="tool_use", id="t1", name="get_corner_metrics", input={"lap_number": 999})],
            stop_reason="tool_use",
        ),
        LLMResponse(content=[ContentBlock(type="text", text="That lap doesn't exist in this session.")], stop_reason="end_turn"),
    ])
    result = run_ai_engineer_query(_session(), "analyze lap 999", client=client, cache=InMemoryCache())

    assert result.tool_calls_made[0]["result_had_error"] is True
    assert "doesn't exist" in result.answer


def test_hits_turn_limit_gracefully():
    # script more tool-use turns than the cap allows -- should stop cleanly, not crash
    endless_tool_use = LLMResponse(
        content=[ContentBlock(type="tool_use", id="t1", name="get_session_summary", input={})],
        stop_reason="tool_use",
    )
    client = MockLLMClient([endless_tool_use] * 10)
    result = run_ai_engineer_query(_session(), "loop forever", client=client, cache=InMemoryCache(), max_tool_turns=3)

    assert result.hit_turn_limit is True
    assert client.call_count == 3


def test_cache_hit_avoids_calling_client_again():
    cache = InMemoryCache()
    client = MockLLMClient([
        LLMResponse(content=[ContentBlock(type="text", text="First answer.")], stop_reason="end_turn"),
    ])
    session = _session()

    result1 = run_ai_engineer_query(session, "what's the tyre trend?", client=client, cache=cache)
    assert result1.cached is False
    assert client.call_count == 1

    # second call with an empty response list -- if this hits the client
    # again, MockLLMClient will raise "ran out of scripted responses"
    client2 = MockLLMClient([])
    result2 = run_ai_engineer_query(session, "what's the tyre trend?", client=client2, cache=cache)

    assert result2.cached is True
    assert result2.answer == "First answer."
    assert client2.call_count == 0


def test_different_question_is_not_a_cache_hit():
    cache = InMemoryCache()
    client = MockLLMClient([
        LLMResponse(content=[ContentBlock(type="text", text="Answer A.")], stop_reason="end_turn"),
        LLMResponse(content=[ContentBlock(type="text", text="Answer B.")], stop_reason="end_turn"),
    ])
    session = _session()

    result1 = run_ai_engineer_query(session, "question A", client=client, cache=cache)
    result2 = run_ai_engineer_query(session, "question B", client=client, cache=cache)

    assert result1.answer == "Answer A."
    assert result2.answer == "Answer B."
    assert client.call_count == 2
