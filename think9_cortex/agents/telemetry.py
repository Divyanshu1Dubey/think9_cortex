"""
Agent observability and tracing utilities.
Provides distributed tracing across the agent mesh.
"""

import time
import functools
from typing import Dict, List
from dataclasses import dataclass, field
from datetime import datetime
from contextlib import contextmanager

from core.event_bus import Event
from agents.base_agent import BaseAgent


@dataclass
class TraceSpan:
    """OpenTelemetry-compatible span for tracing agent operations."""
    trace_id: str
    span_id: str
    operation: str
    agent_id: str
    parent_span_id: str = None
    start_time: float = field(default_factory=time.time)
    end_time: float = None
    attributes: Dict = field(default_factory=dict)
    events: List = field(default_factory=list)

    def set_attribute(self, key: str, value):
        self.attributes[key] = value

    def add_event(self, name: str, attributes: Dict = None):
        self.events.append({
            "name": name,
            "timestamp": time.time(),
            "attributes": attributes or {},
        })

    def finish(self):
        self.end_time = time.time()

    @property
    def duration_ms(self) -> float:
        end = self.end_time or time.time()
        return (end - self.start_time) * 1000


class Tracer:
    """Singleton tracer for the entire Cortex mesh."""
    _instance = None
    _spans: Dict[str, TraceSpan] = {}

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._spans = {}
        return cls._instance

    @contextmanager
    def span(self, operation: str, agent_id: str, parent_span_id: str = None):
        trace_id = parent_span_id or f"trace_{int(time.time()*1000)}"
        span_id = f"span_{agent_id}_{int(time.time()*1000)}"
        span = TraceSpan(
            trace_id=trace_id,
            span_id=span_id,
            operation=operation,
            agent_id=agent_id,
            parent_span_id=parent_span_id,
        )
        self._spans[span_id] = span
        try:
            yield span
        finally:
            span.finish()

    def get_trace(self, trace_id: str) -> List[TraceSpan]:
        return [s for s in self._spans.values() if s.trace_id == trace_id]

    def get_all_spans(self) -> List[TraceSpan]:
        return list(self._spans.values())


tracer = Tracer()


def traced(operation_name: str):
    """Decorator to automatically trace agent method calls."""
    def decorator(func):
        @functools.wraps(func)
        def wrapper(self, *args, **kwargs):
            with tracer.span(operation_name, self.agent_id) as span:
                span.set_attribute("args", str(args)[:200])
                result = func(self, *args, **kwargs)
                span.set_attribute("result_type", type(result).__name__)
                return result
        return wrapper
    return decorator
