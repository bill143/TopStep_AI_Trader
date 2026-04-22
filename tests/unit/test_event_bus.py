# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Fusion §A - event bus
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Unit tests for EventBus."""

from __future__ import annotations

from app.core.event_bus import Event, EventBus, EventType


class TestEventBus:
    def test_subscribe_and_publish(self):
        bus = EventBus()
        seen: list[Event] = []
        bus.subscribe(EventType.SIGNAL, seen.append)
        bus.publish(Event(type=EventType.SIGNAL, payload={"x": 1}))
        assert len(seen) == 1
        assert seen[0].payload == {"x": 1}

    def test_wrong_type_not_delivered(self):
        bus = EventBus()
        seen: list[Event] = []
        bus.subscribe(EventType.SIGNAL, seen.append)
        bus.publish(Event(type=EventType.CANDLE, payload=None))
        assert seen == []

    def test_subscribe_all_catches_every_type(self):
        bus = EventBus()
        seen: list[Event] = []
        bus.subscribe_all(seen.append)
        bus.publish(Event(type=EventType.SIGNAL, payload=1))
        bus.publish(Event(type=EventType.CANDLE, payload=2))
        assert len(seen) == 2

    def test_unsubscribe(self):
        bus = EventBus()
        seen: list[Event] = []
        bus.subscribe(EventType.SIGNAL, seen.append)
        bus.unsubscribe(EventType.SIGNAL, seen.append)
        bus.publish(Event(type=EventType.SIGNAL, payload=1))
        assert seen == []

    def test_unsubscribe_unknown_is_noop(self):
        bus = EventBus()
        bus.unsubscribe(EventType.SIGNAL, lambda e: None)

    def test_listener_exception_does_not_break_publishing(self):
        bus = EventBus()
        seen: list[Event] = []

        def bad(e):
            raise RuntimeError("broken")

        bus.subscribe(EventType.SIGNAL, bad)
        bus.subscribe(EventType.SIGNAL, seen.append)
        bus.publish(Event(type=EventType.SIGNAL, payload="ok"))
        assert len(seen) == 1

    def test_listener_count(self):
        bus = EventBus()
        assert bus.listener_count() == 0
        bus.subscribe(EventType.SIGNAL, lambda e: None)
        bus.subscribe(EventType.CANDLE, lambda e: None)
        bus.subscribe_all(lambda e: None)
        assert bus.listener_count(EventType.SIGNAL) == 2  # type-specific + any
        assert bus.listener_count() == 3
