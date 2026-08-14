"""
Think9 Cortex — Core Event Bus
Inter-agent asynchronous communication backbone using Redis-free
lightweight in-process event system with pub/sub semantics.
"""

import threading
import queue
import time
import json
import hashlib
from dataclasses import dataclass, field, asdict
from typing import Any, Callable, Dict, List, Optional
from datetime import datetime, timezone
from enum import Enum


class EventPriority(Enum):
    LOW = 1
    NORMAL = 2
    HIGH = 3
    CRITICAL = 4


class EventType(Enum):
    CONSUMER_SIGNAL = "consumer_signal"
    SUPPLY_CHAIN_UPDATE = "supply_chain_update"
    DECISION_REQUEST = "decision_request"
    CONTENT_GENERATED = "content_generated"
    FEEDBACK_RECEIVED = "feedback_received"
    KNOWLEDGE_INGESTED = "knowledge_ingested"
    VENDOR_QUOTE = "vendor_quote"
    ANOMALY_DETECTED = "anomaly_detected"
    AGENT_COMPLETED = "agent_completed"
    HUMAN_APPROVAL = "human_approval"
    MODEL_INFERENCE = "model_inference"
    METRIC_REPORT = "metric_report"


@dataclass
class Event:
    """Immutable event envelope for inter-agent communication."""
    event_type: str
    source_agent: str
    payload: Dict[str, Any]
    priority: EventPriority = EventPriority.NORMAL
    event_id: str = field(default_factory=lambda: hashlib.sha256(
        f"{time.time()}{__name__}".encode()
    ).hexdigest()[:16])
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    trace_id: Optional[str] = None
    parent_event_id: Optional[str] = None
    retry_count: int = 0
    ttl: int = 300  # seconds

    def to_dict(self) -> dict:
        data = asdict(self)
        data["priority"] = self.priority.name
        return data

    def is_expired(self) -> bool:
        event_time = datetime.fromisoformat(self.timestamp)
        return (datetime.now(timezone.utc) - event_time).total_seconds() > self.ttl


class EventBus:
    """
    Thread-safe event bus with priority ordering, dead-letter queue,
    and subscription management. Designed as a lightweight alternative
    to Redis pub/sub for single-instance deployments.
    """

    def __init__(self):
        self._subscribers: Dict[str, List[Callable]] = {}
        self._priority_queue: queue.PriorityQueue = queue.PriorityQueue()
        self._dead_letter_queue: List[Event] = []
        self._lock = threading.RLock()
        self._running = False
        self._metrics = {
            "events_published": 0,
            "events_delivered": 0,
            "events_dropped": 0,
            "avg_latency_ms": 0.0,
        }

    def subscribe(self, event_pattern: str, handler: Callable[[Event], None]):
        """Subscribe a handler to events matching a pattern (supports wildcards)."""
        with self._lock:
            if event_pattern not in self._subscribers:
                self._subscribers[event_pattern] = []
            self._subscribers[event_pattern].append(handler)

    def unsubscribe(self, event_pattern: str, handler: Callable):
        """Remove a handler subscription."""
        with self._lock:
            if event_pattern in self._subscribers:
                self._subscribers[event_pattern].remove(handler)

    def publish(self, event: Event) -> str:
        """Publish an event to the bus. Returns event_id for tracing."""
        if event.is_expired():
            self._metrics["events_dropped"] += 1
            return event.event_id

        with self._lock:
            self._metrics["events_published"] += 1

        # Priority queue: (-priority, timestamp, event)
        self._priority_queue.put(
            (-event.priority.value, time.time(), event)
        )
        return event.event_id

    def start(self):
        """Start the event dispatch loop in a daemon thread."""
        self._running = True
        dispatch_thread = threading.Thread(target=self._dispatch_loop, daemon=True)
        dispatch_thread.start()

    def stop(self):
        """Gracefully stop the event bus."""
        self._running = False

    def drain(self, timeout: float = 5.0):
        """Dispatch all remaining queued events after stopping.
        Call after stop() so no new publishes arrive.
        """
        deadline = time.time() + timeout
        drained = 0
        while time.time() < deadline:
            try:
                _, _, event = self._priority_queue.get(timeout=0.05)
                self._dispatch(event)
                self._metrics["events_delivered"] += 1
                drained += 1
            except queue.Empty:
                break
        if drained:
            print(f"[EventBus] Drained {drained} remaining events")

    def _dispatch_loop(self):
        while self._running:
            try:
                _, _, event = self._priority_queue.get(timeout=0.1)
                start = time.time()
                self._dispatch(event)
                latency = (time.time() - start) * 1000

                # Rolling average
                n = self._metrics["events_delivered"]
                self._metrics["avg_latency_ms"] = (
                    (self._metrics["avg_latency_ms"] * n + latency) / (n + 1)
                )
                self._metrics["events_delivered"] += 1
            except queue.Empty:
                continue
            except Exception as e:
                print(f"[EventBus] Dispatch error: {e}")

    def _dispatch(self, event: Event):
        """Deliver event to all matching subscribers."""
        matching_handlers = []
        with self._lock:
            for pattern, handlers in self._subscribers.items():
                if self._matches_pattern(event.event_type, pattern):
                    matching_handlers.extend(handlers)

        for handler in matching_handlers:
            try:
                handler(event)
            except Exception as e:
                print(f"[EventBus] Handler error for {event.event_id}: {e}")
                if event.retry_count < 3:
                    event.retry_count += 1
                    self.publish(event)
                else:
                    self._dead_letter_queue.append(event)

    @staticmethod
    def _matches_pattern(event_type: str, pattern: str) -> bool:
        """Support wildcard subscription patterns."""
        if pattern == "*" or event_type == pattern:
            return True
        if pattern.endswith("*") and event_type.startswith(pattern[:-1]):
            return True
        return False

    def get_metrics(self) -> dict:
        return dict(self._metrics)


# Global event bus instance — single source of truth for all agent communication
global_event_bus = EventBus()
