import asyncio
import pytest

from app.services.circuit_breaker import (
    CircuitBreaker,
    CircuitOpen,
    CLOSED,
    OPEN,
    HALF_OPEN,
)
from app.services.errors import ToolUnavailable


def create_breaker():
    return CircuitBreaker(
        "account_lookup",
        failure_threshold=5,
        recovery_timeout=30.0,
        counts_as_failure=(ToolUnavailable,),
    )


async def successful_lookup():
    return {"account_id": "123", "status": "active"}


async def failed_lookup():
    raise ToolUnavailable("Billing system unavailable")


def test_successful_request():
    breaker = create_breaker()

    result = asyncio.run(
        breaker.call(successful_lookup)
    )

    assert result["account_id"] == "123"
    assert breaker.state == CLOSED


def test_circuit_opens_after_five_failures():
    breaker = create_breaker()

    for _ in range(5):
        with pytest.raises(ToolUnavailable):
            asyncio.run(breaker.call(failed_lookup))

    assert breaker.state == OPEN


def test_open_circuit_blocks_requests():
    breaker = create_breaker()

    for _ in range(5):
        with pytest.raises(ToolUnavailable):
            asyncio.run(breaker.call(failed_lookup))

    with pytest.raises(CircuitOpen):
        asyncio.run(breaker.call(successful_lookup))

    assert breaker.state == OPEN


def test_circuit_recovers_after_timeout(monkeypatch):
    breaker = create_breaker()

    current_time = [100.0]

    monkeypatch.setattr(
        "app.services.circuit_breaker.time.monotonic",
        lambda: current_time[0],
    )

    for _ in range(5):
        with pytest.raises(ToolUnavailable):
            asyncio.run(breaker.call(failed_lookup))

    assert breaker.state == OPEN

    current_time[0] += 31.0

    async def recovery_probe():
        assert breaker.state == HALF_OPEN
        return {"status": "recovered"}

    result = asyncio.run(
        breaker.call(recovery_probe)
    )

    assert result["status"] == "recovered"
    assert breaker.state == CLOSED

def test_account_lookup_integration(monkeypatch):
    from app.services import account_tool

    test_breaker = create_breaker()

    monkeypatch.setattr(
        account_tool, "breaker", test_breaker
    )

    calls = []

    async def unavailable_account(account_id):
        calls.append(account_id)
        raise ToolUnavailable("Billing system unavailable")

    monkeypatch.setattr(
        account_tool,
        "_lookup_account",
        unavailable_account,
    )

    for _ in range(5):
        with pytest.raises(ToolUnavailable):
            asyncio.run(
                account_tool.lookup_account("123")
            )

    assert test_breaker.state == OPEN

    with pytest.raises(ToolUnavailable) as exc:
        asyncio.run(
            account_tool.lookup_account("123")
        )

    assert isinstance(exc.value.__cause__, CircuitOpen)
    assert len(calls) == 5



def test_failed_recovery_reopens_circuit(monkeypatch):
    breaker = create_breaker()

    current_time = [100.0]

    monkeypatch.setattr(
        "app.services.circuit_breaker.time.monotonic",
        lambda: current_time[0],
    )

    for _ in range(5):
        with pytest.raises(ToolUnavailable):
            asyncio.run(breaker.call(failed_lookup))

    assert breaker.state == OPEN

    current_time[0] += 31.0

    async def failed_recovery():
        assert breaker.state == HALF_OPEN
        raise ToolUnavailable("Still unavailable")

    with pytest.raises(ToolUnavailable):
        asyncio.run(breaker.call(failed_recovery))

    assert breaker.state == OPEN

    with pytest.raises(CircuitOpen):
        asyncio.run(breaker.call(successful_lookup))


def test_concurrent_requests_blocked():
    breaker = create_breaker()

    async def run_test():
        for _ in range(5):
            with pytest.raises(ToolUnavailable):
                await breaker.call(failed_lookup)

        assert breaker.state == OPEN

        results = await asyncio.gather(
            *[
                breaker.call(successful_lookup)
                for _ in range(10)
            ],
            return_exceptions=True,
        )

        assert all(
            isinstance(result, CircuitOpen)
            for result in results
        )

        assert breaker.state == OPEN

    asyncio.run(run_test())

