import json
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from src.core.config.policy import PLAN_ENTITLEMENTS
from src.core.security import plan_entitlements
from src.core.security.plan_entitlements import (
    PremiumQuotaExceeded,
    consume_plan_entitlement,
    premium_quota_exceeded_response,
    require_plan_entitlement,
)


class AtomicRedisStub:
    def __init__(self):
        self.values = {}
        self.keys = []
        self.calls = 0
        self.lock = threading.Lock()

    def eval(self, _script, _numkeys, key, limit, _ttl):
        with self.lock:
            self.calls += 1
            self.keys.append(key)
            current = self.values.get(key, 0)
            if current >= int(limit):
                return [0, 0]
            updated = current + 1
            self.values[key] = updated
            return [1, int(limit) - updated]


@pytest.fixture
def fake_redis(monkeypatch):
    client = AtomicRedisStub()
    monkeypatch.setattr(plan_entitlements, "_redis_client", client)
    return client


def test_basic_plan_allows_three_monthly_briefs_then_exhausts(fake_redis):
    assert PLAN_ENTITLEMENTS["BASIC"]["max_pre_call_briefs_per_month"] == 3

    results = [consume_plan_entitlement("tenant-a", "STARTER", "pre_call_brief") for _ in range(3)]

    assert [result.remaining_premium_tastes for result in results] == [2, 1, 0]
    with pytest.raises(PremiumQuotaExceeded) as error:
        require_plan_entitlement("tenant-a", "STARTER", "pre_call_brief")
    assert error.value.status_code == 402
    assert error.value.detail == "Premium quota exceeded"


@pytest.mark.asyncio
async def test_quota_exhaustion_response_is_upgrade_ready(fake_redis):
    for _ in range(3):
        consume_plan_entitlement("tenant-a", "STARTER", "pre_call_brief")
    with pytest.raises(PremiumQuotaExceeded) as error:
        require_plan_entitlement("tenant-a", "STARTER", "pre_call_brief")

    response = await premium_quota_exceeded_response(None, error.value)
    assert response.status_code == 402
    assert json.loads(response.body) == {
        "detail": "Premium quota exceeded",
        "upgrade_required": True,
        "remaining_premium_tastes": 0,
    }


def test_basic_quota_counter_is_atomic_and_tenant_scoped(fake_redis):
    def consume(tenant_id):
        return consume_plan_entitlement(tenant_id, "FREE", "call_analysis").allowed

    with ThreadPoolExecutor(max_workers=12) as executor:
        allowed = list(executor.map(consume, ["tenant-a"] * 8 + ["tenant-b"] * 4))

    assert sum(allowed[:8]) == 2
    assert sum(allowed[8:]) == 2
    assert len(set(fake_redis.keys)) == 2
    assert all(":call_analysis" in key for key in fake_redis.keys)


def test_premium_plan_is_unlimited_without_counter(fake_redis):
    for _ in range(5):
        result = require_plan_entitlement("tenant-premium", "PRO", "call_analysis")
        assert result.allowed
        assert result.remaining_premium_tastes is None

    assert fake_redis.calls == 0


def test_marketing_teaser_is_a_single_lifetime_taste(fake_redis):
    first = consume_plan_entitlement("tenant-a", "FREE", "marketing_advisor")
    second = consume_plan_entitlement("tenant-a", "FREE", "marketing_advisor")

    assert first.allowed and first.remaining_premium_tastes == 0
    assert not second.allowed
    assert ":lifetime:marketing_advisor" in fake_redis.keys[0]


def test_basic_call_copilot_allows_two_monthly_analyses_then_exhausts(fake_redis):
    results = [consume_plan_entitlement("tenant-a", "STARTER", "call_analysis") for _ in range(2)]

    assert [result.remaining_premium_tastes for result in results] == [1, 0]
    with pytest.raises(PremiumQuotaExceeded):
        require_plan_entitlement("tenant-a", "STARTER", "call_analysis")


def test_basic_lead_warming_is_locked_without_consuming_counter(fake_redis):
    with pytest.raises(PremiumQuotaExceeded) as error:
        require_plan_entitlement("tenant-a", "STARTER", "lead_warming")

    assert error.value.status_code == 402
    assert fake_redis.calls == 0


def test_basic_taste_limits_are_isolated_per_tenant_and_feature(fake_redis):
    assert consume_plan_entitlement("tenant-a", "STARTER", "call_analysis").allowed
    assert consume_plan_entitlement("tenant-a", "STARTER", "call_analysis").allowed
    assert consume_plan_entitlement("tenant-b", "STARTER", "call_analysis").allowed

    keys = fake_redis.keys
    assert any("plan-entitlement:tenant-a:" in key and ":call_analysis" in key for key in keys)
    assert any("plan-entitlement:tenant-b:" in key and ":call_analysis" in key for key in keys)
