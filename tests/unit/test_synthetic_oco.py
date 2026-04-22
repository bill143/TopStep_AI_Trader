# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Synthetic OCO (cancel-before-flatten) (feature #2)
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Unit tests for SyntheticOCO."""

from __future__ import annotations

import pytest

from execution.order_primitives.synthetic_oco import (
    OCOEvent,
    OrderStatus,
    SyntheticOCO,
)


class FakeBroker:
    def __init__(self, raise_on: set[str] | None = None):
        self.cancel_calls: list[str] = []
        self._raise_on = raise_on or set()

    def cancel_order(self, order_id: str) -> None:
        self.cancel_calls.append(order_id)
        if order_id in self._raise_on:
            raise RuntimeError(f"broker rejected cancel for {order_id}")


class OrderedCallRecorder:
    """Records the order in which callbacks + broker calls occur."""

    def __init__(self):
        self.events: list[str] = []

    def flatten(self, pid: str):
        self.events.append(f"flatten:{pid}")

    def resolved(self, pid: str, event: OCOEvent):
        self.events.append(f"resolved:{pid}:{event.value}")


class TestRegistration:
    def test_basic_register(self):
        b = FakeBroker()
        oco = SyntheticOCO(b)
        oco.register("p1", "sl-1", "tp-1")
        assert oco.is_registered("p1")

    def test_double_register_rejected(self):
        b = FakeBroker()
        oco = SyntheticOCO(b)
        oco.register("p1", "sl-1", "tp-1")
        with pytest.raises(ValueError):
            oco.register("p1", "sl-2", "tp-2")

    def test_same_order_id_for_both_legs_rejected(self):
        b = FakeBroker()
        oco = SyntheticOCO(b)
        with pytest.raises(ValueError):
            oco.register("p1", "x", "x")

    def test_get_pair_reflects_registration(self):
        b = FakeBroker()
        oco = SyntheticOCO(b)
        oco.register("p1", "sl-1", "tp-1")
        pair = oco.get_pair("p1")
        assert pair is not None
        assert pair.stop.order_id == "sl-1"
        assert pair.target.order_id == "tp-1"


class TestCancelBeforeFlatten:
    def test_stop_fill_cancels_target_before_flatten(self):
        """THE core invariant: sibling cancel attempt MUST precede flatten callback."""

        b = FakeBroker()
        rec = OrderedCallRecorder()

        class Broker:
            def __init__(self, recorder):
                self.recorder = recorder
                self.cancel_calls: list[str] = []

            def cancel_order(self, order_id: str) -> None:
                self.recorder.events.append(f"broker_cancel:{order_id}")
                self.cancel_calls.append(order_id)

        broker = Broker(rec)
        oco = SyntheticOCO(broker)
        oco.register("p1", "sl-1", "tp-1", on_flatten=rec.flatten, on_resolved=rec.resolved)
        oco.handle_event("p1", OCOEvent.STOP_FILLED)

        # Order invariant: broker_cancel(tp-1) precedes flatten(p1)
        assert rec.events[0] == "broker_cancel:tp-1"
        assert rec.events[1] == "flatten:p1"
        assert rec.events[2] == "resolved:p1:stop_filled"

    def test_target_fill_cancels_stop_before_flatten(self):
        rec = OrderedCallRecorder()

        class Broker:
            def __init__(self, recorder):
                self.recorder = recorder

            def cancel_order(self, order_id: str) -> None:
                self.recorder.events.append(f"broker_cancel:{order_id}")

        oco = SyntheticOCO(Broker(rec))
        oco.register("p1", "sl-1", "tp-1", on_flatten=rec.flatten, on_resolved=rec.resolved)
        oco.handle_event("p1", OCOEvent.TARGET_FILLED)

        assert rec.events == [
            "broker_cancel:sl-1",
            "flatten:p1",
            "resolved:p1:target_filled",
        ]

    def test_pair_state_after_resolve(self):
        b = FakeBroker()
        oco = SyntheticOCO(b)
        oco.register("p1", "sl-1", "tp-1")
        oco.handle_event("p1", OCOEvent.STOP_FILLED)

        pair = oco.get_pair("p1")
        assert pair.resolved is True
        assert pair.resolution_event is OCOEvent.STOP_FILLED
        assert pair.stop.status is OrderStatus.FILLED
        assert pair.target.status is OrderStatus.CANCELLED
        assert pair.sibling_cancel_attempted is True


class TestIdempotency:
    def test_double_resolve_is_noop(self):
        b = FakeBroker()
        oco = SyntheticOCO(b)
        oco.register("p1", "sl-1", "tp-1")
        oco.handle_event("p1", OCOEvent.STOP_FILLED)
        b.cancel_calls.clear()

        # Second event - as could be driven by the broker's confirmation of our
        # own cancel - must not trigger a second cancel.
        oco.handle_event("p1", OCOEvent.TARGET_CANCELLED)
        assert b.cancel_calls == []

    def test_handle_event_for_unknown_position_is_noop(self):
        b = FakeBroker()
        oco = SyntheticOCO(b)
        oco.handle_event("never-registered", OCOEvent.STOP_FILLED)
        assert b.cancel_calls == []

    def test_broker_cancel_exception_marks_cancelled_locally(self):
        b = FakeBroker(raise_on={"tp-1"})
        oco = SyntheticOCO(b)
        oco.register("p1", "sl-1", "tp-1")
        # Should NOT propagate the exception - cancel is idempotent from engine POV.
        oco.handle_event("p1", OCOEvent.STOP_FILLED)
        pair = oco.get_pair("p1")
        assert pair.target.status is OrderStatus.CANCELLED

    def test_cancel_event_path(self):
        """If the user cancels the stop manually, target must still be cancelled."""

        b = FakeBroker()
        oco = SyntheticOCO(b)
        oco.register("p1", "sl-1", "tp-1")
        oco.handle_event("p1", OCOEvent.STOP_CANCELLED)
        assert b.cancel_calls == ["tp-1"]
        pair = oco.get_pair("p1")
        assert pair.stop.status is OrderStatus.CANCELLED
        assert pair.target.status is OrderStatus.CANCELLED


class TestCallbackFailures:
    def test_on_flatten_exception_does_not_break_oco(self):
        b = FakeBroker()
        oco = SyntheticOCO(b)

        def boom(pid: str):
            raise RuntimeError("flatten broke")

        oco.register("p1", "sl-1", "tp-1", on_flatten=boom)
        # Must not raise - OCO resolution is still consistent.
        oco.handle_event("p1", OCOEvent.STOP_FILLED)
        pair = oco.get_pair("p1")
        assert pair.resolved is True

    def test_on_resolved_exception_does_not_break_oco(self):
        b = FakeBroker()
        oco = SyntheticOCO(b)

        def boom(pid: str, ev: OCOEvent):
            raise RuntimeError("resolved broke")

        oco.register("p1", "sl-1", "tp-1", on_resolved=boom)
        oco.handle_event("p1", OCOEvent.STOP_FILLED)
        pair = oco.get_pair("p1")
        assert pair.resolved is True


class TestDiscard:
    def test_discard_removes_pair(self):
        b = FakeBroker()
        oco = SyntheticOCO(b)
        oco.register("p1", "sl-1", "tp-1")
        oco.discard("p1")
        assert not oco.is_registered("p1")

    def test_discard_unknown_is_noop(self):
        b = FakeBroker()
        oco = SyntheticOCO(b)
        oco.discard("unknown")  # no exception
