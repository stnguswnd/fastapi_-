from marketing_agent.services import CriticService


def test_critic_adds_sales_warning_when_no_sales_evidence():
    ans = "구매수가 늘었다고 볼 수 있습니다."
    result = CriticService().review(ans, [])
    assert "구매수/판매량 데이터는 직접 확인되지" in result["revised_answer"]
