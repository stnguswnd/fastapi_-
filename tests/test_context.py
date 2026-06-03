from marketing_agent.context import ContextPackBuilder


def test_context_pack_includes_evidence_levels():
    pack = ContextPackBuilder(token_budget=1000).build(
        user_query="test",
        evidence_items=[{"claim": "A claim", "evidence_level": "A", "source_tool": "db"}],
        tool_results=[],
    )
    titles = [s["title"] for s in pack["sections"]]
    assert "evidence_A" in titles
