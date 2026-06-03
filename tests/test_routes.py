from marketing_agent.agent.routing.decisions import route_after_commerce


def test_route_after_commerce_with_candidates():
    assert route_after_commerce({"candidate_products": [{"x": 1}]}) == "metrics"


def test_route_after_commerce_without_candidates():
    assert route_after_commerce({"candidate_products": []}) == "web_search"
