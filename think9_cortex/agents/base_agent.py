"""
Think9 Cortex — Base Agent Abstract Class
Defines the contract all agents must implement, with built-in observability,
health checks, and lifecycle management.
"""

import threading
import time
import uuid
import queue
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Any
from datetime import datetime, timezone
from enum import Enum
from dataclasses import dataclass, field

from core.event_bus import Event, EventType, EventPriority, global_event_bus


class AgentStatus(Enum):
    INITIALIZED = "initialized"
    IDLE = "idle"
    PROCESSING = "processing"
    WAITING_INPUT = "waiting_input"
    ERROR = "error"
    SHUTDOWN = "shutdown"


class AgentCapability(Enum):
    TEXT_ANALYSIS = "text_analysis"
    SENTIMENT_ANALYSIS = "sentiment_analysis"
    TREND_DETECTION = "trend_detection"
    NLP_CLASSIFICATION = "nlp_classification"
    VENDOR_COMPARISON = "vendor_comparison"
    RISK_ASSESSMENT = "risk_assessment"
    DOCUMENT_INGESTION = "document_ingestion"
    VECTOR_SEARCH = "vector_search"
    CONTENT_GENERATION = "content_generation"
    REPORT_SYNTHESIS = "report_synthesis"
    FEEDBACK_TRIAGE = "feedback_triage"
    EMBEDDING_GENERATION = "embedding_generation"


@dataclass
class AgentHealth:
    """Runtime health telemetry for monitoring and auto-scaling decisions."""
    agent_id: str
    status: AgentStatus = AgentStatus.INITIALIZED
    last_heartbeat: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    tasks_processed: int = 0
    tasks_failed: int = 0
    avg_processing_time_ms: float = 0.0
    queue_depth: int = 0
    last_error: Optional[str] = None

    def heartbeat(self):
        self.last_heartbeat = datetime.now(timezone.utc).isoformat()

    def record_success(self, processing_time_ms: float):
        self.tasks_processed += 1
        n = self.tasks_processed
        self.avg_processing_time_ms = (
            (self.avg_processing_time_ms * (n - 1) + processing_time_ms) / n
        )

    def record_failure(self, error: str):
        self.tasks_failed += 1
        self.last_error = error
        self.status = AgentStatus.ERROR


class BaseAgent(ABC):
    """
    Abstract base for all Think9 Cortex agents.
    Provides: lifecycle management, event bus integration, health monitoring,
    observability, and standardized error handling.
    """

    def __init__(self, name: str, capabilities: List[AgentCapability],
                 description: str = ""):
        self.agent_id = f"{name.lower()}_{uuid.uuid4().hex[:8]}"
        self.name = name
        self.capabilities = capabilities
        self.description = description
        self.health = AgentHealth(agent_id=self.agent_id)
        self._input_queue: queue.Queue = queue.Queue()
        self._running = False
        self._worker_thread: Optional[threading.Thread] = None
        self._processed_events: List[str] = []

    def start(self):
        """Start agent worker thread and register event handlers."""
        self._running = True
        self.health.status = AgentStatus.IDLE
        self._register_handlers()
        self._worker_thread = threading.Thread(target=self._run, daemon=True)
        self._worker_thread.start()
        print(f"[{self.name}] Agent started — {self.agent_id}")

    def stop(self):
        """Graceful shutdown."""
        self._running = False
        self.health.status = AgentStatus.SHUTDOWN
        if self._worker_thread:
            self._worker_thread.join(timeout=5)

    def _run(self):
        while self._running:
            try:
                event = self._input_queue.get(timeout=1)
                self.health.heartbeat()
                self.health.status = AgentStatus.PROCESSING
                start = time.time()
                self.process_event(event)
                elapsed = (time.time() - start) * 1000
                self.health.record_success(elapsed)
                self._processed_events.append(event.event_id)
                self.health.status = AgentStatus.IDLE
            except queue.Empty:
                self.health.status = AgentStatus.IDLE
                continue
            except Exception as e:
                self.health.record_failure(str(e))
                print(f"[{self.name}] Error: {e}")

    def enqueue(self, event: Event):
        """Accept an event for asynchronous processing."""
        self._input_queue.put(event)
        self.health.queue_depth = self._input_queue.qsize()

    def emit(self, event_type: str, payload: Dict[str, Any],
             priority: EventPriority = EventPriority.NORMAL,
             trace_id: Optional[str] = None) -> str:
        """Publish an event on the global bus."""
        event = Event(
            event_type=event_type,
            source_agent=self.agent_id,
            payload=payload,
            priority=priority,
            trace_id=trace_id,
        )
        return global_event_bus.publish(event)

    @abstractmethod
    def _register_handlers(self):
        """Register interest in specific event types on the bus."""
        pass

    @abstractmethod
    def process_event(self, event: Event):
        """Core logic — process a received event."""
        pass

    def get_health(self) -> dict:
        h = self.health
        return {
            "agent_id": h.agent_id,
            "name": self.name,
            "status": h.status.value,
            "tasks_processed": h.tasks_processed,
            "tasks_failed": h.tasks_failed,
            "success_rate": (h.tasks_processed - h.tasks_failed) / max(h.tasks_processed, 1),
            "avg_processing_time_ms": round(h.avg_processing_time_ms, 2),
            "queue_depth": h.queue_depth,
            "last_heartbeat": h.last_heartbeat,
            "capabilities": [c.value for c in self.capabilities],
        }
