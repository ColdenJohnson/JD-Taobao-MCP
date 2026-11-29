import asyncio
import time
from dataclasses import replace

from jd_taobao_mcp.config import Settings
from jd_taobao_mcp.service import ShoppingBrowserService

URL = "https://item.taobao.com/item.htm?id=1"


def _service(results):
    svc = ShoppingBrowserService(
        replace(Settings.from_env(), detail_min_interval_ms=300, verification_cooldown_ms=60_000)
    )
    calls = []

    async def fake(url, platform):
        calls.append(time.monotonic())
        return results.pop(0)

    svc._get_product_detail = fake
    return svc, calls


def test_detail_pages_are_spaced(monkeypatch):
    monkeypatch.setattr("jd_taobao_mcp.service.random.uniform", lambda a, b: 0)
    svc, calls = _service([{"success": True}, {"success": True}])
    asyncio.run(svc.get_product_detail(URL))
    asyncio.run(svc.get_product_detail(URL))
    assert calls[1] - calls[0] >= 0.29


def test_cooldown_after_risk_control():
    svc, calls = _service([{"success": False, "requires_user_login": True}])
    asyncio.run(svc.get_product_detail(URL))
    blocked = asyncio.run(svc.get_product_detail(URL))
    assert len(calls) == 1  # second call never touched the browser
    assert blocked["success"] is False and blocked["cooldown_remaining_s"] > 0
