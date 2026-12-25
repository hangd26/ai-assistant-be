from __future__ import annotations

from app.services.idempotency import IdempotencyService


def test_repeated_key_does_not_execute_twice() -> None:
    """Idempotency: a retry with the same key returns the existing result."""

    service = IdempotencyService(store={})
    call_count = 0

    def executor() -> dict[str, str]:
        nonlocal call_count
        call_count += 1
        return {"status": "success"}

    first_created, first_result = service.execute_safely("execute-1", ticket_id="ticket-1", action="grant_vpn", executor=executor)
    second_created, second_result = service.execute_safely("execute-1", ticket_id="ticket-1", action="grant_vpn", executor=executor)

    assert first_created is True
    assert second_created is False
    assert first_result == second_result == {"status": "success"}
    assert call_count == 1


def test_different_keys_execute_separately() -> None:
    """Different idempotency keys represent independent action executions."""

    service = IdempotencyService(store={})
    calls: list[str] = []

    def executor(label: str):
        def execute() -> dict[str, str]:
            calls.append(label)
            return {"status": label}
        return execute

    first = service.execute_safely("key-a", ticket_id="ticket-1", action="grant_vpn", executor=executor("a"))
    second = service.execute_safely("key-b", ticket_id="ticket-1", action="grant_vpn", executor=executor("b"))

    assert first[0] is True
    assert second[0] is True
    assert calls == ["a", "b"]
