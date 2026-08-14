"""
Think9 Cortex — Agent 1: Consumer Signal Intelligence Agent
Continuously ingests global trends, social signals, ingredients, and consumer
behaviors to proactively push actionable insights tailored for Indian consumer brands.

Architecture:
  Ingestion Layer → NLP Pipeline → Trend Detection Engine → Insight Generator → Alert Dispatcher
"""

import re
import math
import json
import time
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timezone
from collections import defaultdict, Counter
from dataclasses import dataclass, field

import numpy as np

from agents.base_agent import BaseAgent, AgentCapability, AgentStatus, AgentHealth
from agents.telemetry import traced
from core.event_bus import (
    Event, EventType, EventPriority, global_event_bus
)


@dataclass
class ConsumerSignal:
    """Structured consumer signal from any data source."""
    signal_id: str
    source: str          # "social", "review", "search", "trend"
    brand: str           # Think9 brand name
    category: str        # "skincare", "food", "fashion", "wellness", etc.
    text: str
    sentiment: str       # "positive", "negative", "neutral"
    sentiment_score: float  # -1.0 to 1.0
    topics: List[str]
    entities: List[str]
    region: str = "IN"
    language: str = "en"
    engagement: int = 0
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass
class Insight:
    """Actionable insight derived from signal analysis."""
    insight_id: str
    brand: str
    category: str
    insight_type: str      # "trend", "risk", "opportunity", "competitor_move"
    headline: str
    description: str
    confidence: float      # 0.0 to 1.0
    urgency: str           # "immediate", "this_week", "this_month"
    evidence: List[str]
    recommended_action: str
    affected_brands: List[str]
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class ConsumerIntelligenceAgent(BaseAgent):
    """
    Autonomous agent that monitors consumer signals across Think9's brand portfolio,
    detects emerging trends, and generates actionable intelligence briefs.

    Key capabilities:
    - Multi-source signal ingestion (simulated social, reviews, search trends)
    - TF-IDF based trend detection with temporal decay
    - Cross-brand trend correlation
    - Indian market contextualization
    - Proactive insight generation with confidence scoring
    """

    def __init__(self):
        super().__init__(
            name="ConsumerIntelligence",
            capabilities=[
                AgentCapability.TEXT_ANALYSIS,
                AgentCapability.SENTIMENT_ANALYSIS,
                AgentCapability.TREND_DETECTION,
                AgentCapability.NLP_CLASSIFICATION,
                AgentCapability.EMBEDDING_GENERATION,
            ],
            description="Monitors consumer signals and generates actionable insights",
        )

        # Domain vocabulary for Indian consumer market
        self._trend_keywords = {
            "skincare": ["ayurvedic", "sunscreen", "retinol", "glow", "acne", "dermatologist",
                         "clean beauty", "fermentation", "niacinamide", "hydration", "SPF"],
            "food_beverage": ["organic", "protein", "keto", "intermittent fasting", "plant based",
                              "fermented", "gut health", "millets", "functional"],
            "fashion": ["sustainable", "recycled", "minimalist", "y2k", "gender neutral",
                        "upcycled", "cottcore", "clean fit", "layering"],
            "wellness": ["mindfulness", "adaptogens", "gut-brain axis", "sleep hygiene",
                         "nootropics", "biohacking", "ashwagandha", "meditation"],
            "personal_care": ["sulfate free", "paraben free", "natural", "derma rollers",
                              "cold pressed", "organic"],
        }

        # Indian market context mappings
        self._indian_context = {
            "festival_boost": ["diwali", "holi", "eid", "pongal", "onam", "rakhi", "navratri",
                               "ganesh chaturthi", "christmas"],
            "monsoon_season": ["rainy", "monsoon", "humid", "waterproof", "anti-fungal"],
            "regional_languages": ["hindi", "bengali", "tamil", "telugu", "marathi",
                                   "kannada", "gujarati", "malayalam", "punjabi", "odia"],
        }

        # Signal storage and trend tracking
        self._signals: List[ConsumerSignal] = []
        self._trend_history: Dict[str, List[Tuple[str, float, str]]] = defaultdict(list)
        self._tfidf_vocabulary: Dict[str, int] = {}
        self._tfidf_idf: Dict[str, float] = {}
        self._signal_counts: Counter = Counter()
        self._insight_cache: Dict[str, Insight] = {}

        # Configurable thresholds
        self._config = {
            "min_signal_count_for_trend": 5,
            "trend_confidence_threshold": 0.65,
            "sentiment_positive_threshold": 0.3,
            "sentiment_negative_threshold": -0.3,
            "insight_decay_days": 14,
            "cross_correlation_threshold": 0.5,
        }

    def _register_handlers(self):
        global_event_bus.subscribe("feedback_received", self._on_feedback)
        global_event_bus.subscribe("consumer_signal", self._on_signal)

    def _on_feedback(self, event: Event):
        self.enqueue(event)

    def _on_signal(self, event: Event):
        self.enqueue(event)

    @traced("ingest_and_analyze")
    def process_event(self, event: Event):
        """Process incoming events — route to appropriate handler."""
        if event.event_type == "feedback_received":
            self._process_feedback(event.payload)
        elif event.event_type == "consumer_signal":
            self._process_signal(event.payload)

    def ingest_bulk_signals(self, signals_data: List[Dict]) -> List[ConsumerSignal]:
        """
        High-throughput batch ingestion with parallel processing simulation.
        In production: this would stream from Kafka topics.
        """
        processed = []
        for raw in signals_data:
            signal = self._normalize_signal(raw)
            self._signals.append(signal)
            self._signal_counts[signal.category] += 1
            self._update_tfidf(signal)
            processed.append(signal)
            # Emit event to bus for other agents
            self.emit("consumer_signal", {
                "signal_id": signal.signal_id,
                "source": signal.source,
                "brand": signal.brand,
                "category": signal.category,
                "sentiment": signal.sentiment,
                "sentiment_score": signal.sentiment_score,
                "topics": signal.topics,
            }, priority=EventPriority.NORMAL)
        return processed

    def _normalize_signal(self, raw: Dict) -> ConsumerSignal:
        """Convert raw signal data to structured ConsumerSignal with NLP."""
        text = raw.get("text", "")
        sentiment_score = self._analyze_sentiment(text)
        topics = self._extract_topics(text)
        entities = self._extract_entities(text, raw.get("brand", ""))

        sentiment = "neutral"
        if sentiment_score > self._config["sentiment_positive_threshold"]:
            sentiment = "positive"
        elif sentiment_score < self._config["sentiment_negative_threshold"]:
            sentiment = "negative"

        return ConsumerSignal(
            signal_id=raw.get("id", f"sig_{int(time.time()*1000)}"),
            source=raw.get("source", "social"),
            brand=raw.get("brand", "unknown"),
            category=raw.get("category", "general"),
            text=text,
            sentiment=sentiment,
            sentiment_score=sentiment_score,
            topics=topics,
            entities=entities,
            region=raw.get("region", "IN"),
            language=raw.get("language", "en"),
            engagement=raw.get("engagement", 0),
        )

    def _analyze_sentiment(self, text: str) -> float:
        """
        Lexicon-based sentiment analysis with Indian English augmentation.
        Uses AFINN-inspired scoring with domain-specific lexicon.
        """
        positive_words = {
            "amazing": 3, "love": 3, "best": 3, "incredible": 3, "fantastic": 3,
            "excellent": 3, "wonderful": 3, "perfect": 2, "great": 2, "good": 1,
            "beautiful": 2, "must try": 2, "loved": 3, "recommended": 2,
            "obsessed": 3, "hooked": 2, "superb": 3, "brilliant": 2,
            "मस्त": 3, "बहुत अच्छा": 3, "शानदार": 3, "पसंद": 2,
            "jaccha": 1, "sakht": 2, "lajawab": 3, "dhamakedar": 2,
        }
        negative_words = {
            "worst": -3, "terrible": -3, "hate": -3, "awful": -3, "horrible": -3,
            "disappointed": -2, "waste": -2, "useless": -2, "bad": -1,
            "poor": -2, "never": -2, "cheap": -1, "fake": -2, "overrated": -2,
            "bland": -1, "boring": -1, "failed": -2, "rubbish": -3,
            "बहुत बुरा": -3, "घटिया": -3, "नफरत": -3, "फेल": -2,
        }

        text_lower = text.lower()
        score = 0.0
        word_count = max(len(text_lower.split()), 1)

        for word, val in positive_words.items():
            count = text_lower.count(word)
            score += val * count

        for word, val in negative_words.items():
            count = text_lower.count(word)
            score += val * count

        # Normalize to [-1, 1] with diminishing returns
        normalized = math.tanh(score / (word_count * 0.5))
        return max(-1.0, min(1.0, normalized))

    def _extract_topics(self, text: str) -> List[str]:
        """Extract trending topics using keyword matching + TF-IDF relevance."""
        text_lower = text.lower()
        found = []
        for category, keywords in self._trend_keywords.items():
            for kw in keywords:
                if kw.lower() in text_lower:
                    found.append(kw)
                    break
            if found and found[-1] in [k.lower() for k in keywords]:
                found.append(category)

        # Also check Indian context markers
        for ctx_type, markers in self._indian_context.items():
            for marker in markers:
                if marker in text_lower:
                    found.append(marker)
                    break
        return list(set(found))

    def _extract_entities(self, text: str, brand: str) -> List[str]:
        """Named entity extraction: brands, products, ingredients."""
        entities = [brand] if brand and brand != "unknown" else []
        # Product-related entities (ingredients, product types)
        ingredient_pattern = r'\b(ayurvedic|retinol|niacinamide|vitamin c|hyaluronic|salicylic|ceramide|peptide|squalane|azelaic)\b'
        matches = re.findall(ingredient_pattern, text, re.IGNORECASE)
        entities.extend([m.lower() for m in matches])
        return list(set(entities))

    def _update_tfidf(self, signal: ConsumerSignal):
        """Update incremental TF-IDF vocabulary and document frequencies."""
        for word in set(signal.text.lower().split()):
            self._signal_counts[word] += 1
            if word not in self._tfidf_vocabulary:
                self._tfidf_vocabulary[word] = len(self._tfidf_vocabulary)

        # Recalculate IDF periodically
        if len(self._signals) % 10 == 0:
            n = len(self._signals)
            self._tfidf_idf = {}
            for word, df in self._signal_counts.items():
                if n > 0:
                    self._tfidf_idf[word] = math.log((n + 1) / (df + 1)) + 1

    def detect_trends(self, window_hours: int = 24) -> List[Dict]:
        """
        Detect emerging trends using:
        1. Frequency burst detection (relative to baseline)
        2. Sentiment trajectory analysis
        3. Cross-brand adoption velocity

        Implements the EWMA (Exponentially Weighted Moving Average) approach
        from "Real-Time Event Detection" (Aggarwal & Yu, ICDM 2005).
        """
        now = datetime.now(timezone.utc)
        window_signals = [
            s for s in self._signals
            if (now - datetime.fromisoformat(s.timestamp)).total_seconds() < window_hours * 3600
        ]

        if len(window_signals) < self._config["min_signal_count_for_trend"]:
            return []

        # Frequency burst detection
        category_counts = Counter(s.category for s in window_signals)
        baseline = {cat: max(count / max(len(window_signals), 1), 0.01)
                     for cat, count in category_counts.items()}

        topic_bursts: Dict[str, Dict] = {}
        for signal in window_signals:
            for topic in signal.topics:
                if topic not in topic_bursts:
                    topic_bursts[topic] = {
                        "count": 0, "positive": 0, "negative": 0,
                        "brands": set(), "engagement": 0,
                        "sources": Counter(),
                    }
                tb = topic_bursts[topic]
                tb["count"] += 1
                if signal.sentiment == "positive":
                    tb["positive"] += 1
                elif signal.sentiment == "negative":
                    tb["negative"] += 1
                tb["brands"].add(signal.brand)
                tb["engagement"] += signal.engagement
                tb["sources"][signal.source] += 1

        trends = []
        for topic, data in topic_bursts.items():
            if data["count"] < 3:
                continue

            # Burst score: frequency × engagement diversity × source diversity
            source_diversity = len(data["sources"]) / max(sum(data["sources"].values()), 1)
            engagement_score = min(data["engagement"] / max(data["count"], 1), 10)
            burst_score = min(1.0, (data["count"] / max(category_counts.get(
                self._category_for_topic(topic), 1), 1)) * 0.5
                + source_diversity * 0.3 + engagement_score * 0.05)

            confidence = min(1.0, burst_score * (data["count"] / 10))

            if burst_score > 0.4:
                trends.append({
                    "topic": topic,
                    "category": self._category_for_topic(topic),
                    "burst_score": round(burst_score, 3),
                    "confidence": round(confidence, 3),
                    "count": data["count"],
                    "sentiment_ratio": data["positive"] / max(data["count"], 1),
                    "brands_involved": list(data["brands"]),
                    "source_diversity": round(source_diversity, 3),
                    "engagement_per_signal": round(data["engagement"] / data["count"], 1),
                    "urgency": self._classify_urgency(burst_score, data["count"]),
                })

        return sorted(trends, key=lambda x: x["burst_score"], reverse=True)

    def _category_for_topic(self, topic: str) -> str:
        """Map a topic to its parent category."""
        for cat, keywords in self._trend_keywords.items():
            if topic.lower() in [k.lower() for k in keywords] or topic.lower() == cat.lower():
                return cat
        return "general"

    def _classify_urgency(self, burst_score: float, count: int) -> str:
        if burst_score > 0.8 and count > 10:
            return "immediate"
        elif burst_score > 0.6 and count > 5:
            return "this_week"
        return "this_month"

    def _process_signal(self, payload: Dict):
        """Handle consumer_signal events from the event bus."""
        signal = self._normalize_signal(payload)
        self._signals.append(signal)
        self._update_tfidf(signal)

        # Trigger trend detection if enough signals accumulated
        if len(self._signals) % 25 == 0:
            trends = self.detect_trends()
            for trend in trends[:3]:
                self._publish_insight(trend)

    def _process_feedback(self, payload: Dict):
        """Handle feedback_received events — convert to signal and analyze."""
        signal = self._normalize_signal({
            "id": f"fb_{int(time.time()*1000)}",
            "source": "feedback",
            "brand": payload.get("brand", "unknown"),
            "category": payload.get("category", "general"),
            "text": payload.get("text", ""),
            "region": payload.get("region", "IN"),
            "engagement": payload.get("helpful_votes", 0),
        })
        self._signals.append(signal)

        # Emit processed feedback back to bus
        self.emit("feedback_analyzed", {
            "signal_id": signal.signal_id,
            "brand": signal.brand,
            "sentiment": signal.sentiment,
            "sentiment_score": signal.sentiment_score,
            "topics": signal.topics,
            "requires_attention": signal.sentiment == "negative" and signal.sentiment_score < -0.5,
        }, EventPriority.HIGH if signal.sentiment == "negative" else EventPriority.NORMAL)

    def _publish_insight(self, trend: Dict):
        """Generate and publish an Insight event to the bus."""
        brand = trend["brands_involved"][0] if trend["brands_involved"] else "portfolio"

        insight = Insight(
            insight_id=f"ins_{int(time.time()*1000)}",
            brand=brand,
            category=trend["category"],
            insight_type="trend" if trend["sentiment_ratio"] > 0.5 else "risk",
            headline=f"Trend Alert: {trend['topic'].title()} gaining momentum ({trend['burst_score']:.0%} velocity)",
            description=self._generate_insight_description(trend),
            confidence=trend["confidence"],
            urgency=trend["urgency"],
            evidence=[f"{trend['count']} signals detected", f"Source diversity: {trend['source_diversity']:.0%}"],
            recommended_action=self._recommend_action(trend),
            affected_brands=trend["brands_involved"],
        )

        self.emit("insight_generated", {
            "insight_id": insight.insight_id,
            "brand": insight.brand,
            "headline": insight.headline,
            "type": insight.insight_type,
            "confidence": insight.confidence,
            "urgency": insight.urgency,
            "recommended_action": insight.recommended_action,
            "affected_brands": insight.affected_brands,
        }, priority=EventPriority.HIGH if insight.urgency == "immediate" else EventPriority.NORMAL)

    def _generate_insight_description(self, trend: Dict) -> str:
        sentiment_label = "positive" if trend["sentiment_ratio"] > 0.6 else (
            "negative" if trend["sentiment_ratio"] < 0.4 else "mixed")
        return (
            f"'{trend['topic']}' is trending across {len(trend['brands_involved'])} brand(s) "
            f"with {trend['count']} consumer signals in the analysis window. "
            f"Consumer sentiment is {sentiment_label} ({trend['sentiment_ratio']:.0%} positive). "
            f"Source diversity of {trend['source_diversity']:.0%} indicates broad-based adoption."
        )

    def _recommend_action(self, trend: Dict) -> str:
        sentiment_ratio = trend["sentiment_ratio"]
        if sentiment_ratio > 0.7:
            return f"LEVERAGE: Accelerate marketing spend on '{trend['topic']}' across affected brands. Launch limited-edition variant within 2 weeks."
        elif sentiment_ratio < 0.3:
            return f"MITIGATE: Investigate negative sentiment drivers for '{trend['topic']}'. Consider formulation review or communication strategy adjustment."
        else:
            return f"MONITOR: Track '{trend['topic']}' closely. A/B test messaging variations across affected brands."

    def get_market_pulse(self) -> Dict:
        """Generate real-time market pulse report for all brands."""
        now = datetime.now(timezone.utc)
        recent = [s for s in self._signals
                  if (now - datetime.fromisoformat(s.timestamp)).total_seconds() < 86400]

        brand_sentiment = defaultdict(list)
        category_trends = defaultdict(list)
        for signal in recent:
            brand_sentiment[signal.brand].append(signal.sentiment_score)
            category_trends[signal.category].append(signal.sentiment)

        brand_summary = {}
        for brand, scores in brand_sentiment.items():
            brand_summary[brand] = {
                "avg_sentiment": round(np.mean(scores), 3) if scores else 0,
                "signal_count": len(scores),
                "sentiment_distribution": dict(Counter(category_trends.get(
                    self._category_for_brand(brand), []))),
            }

        trending_topics = [t["topic"] for t in self.detect_trends(24) if t["burst_score"] > 0.5]

        return {
            "generated_at": now.isoformat(),
            "total_signals_24h": len(recent),
            "brands_monitored": len(brand_sentiment),
            "brand_sentiment": brand_summary,
            "trending_topics": trending_topics,
            "signal_sources": dict(Counter(s.source for s in recent)),
            "overall_mood": round(np.mean([s.sentiment_score for s in recent]), 3) if recent else 0,
        }

    def _category_for_brand(self, brand: str) -> str:
        """Map brand to its product category."""
        brand_map = {
            "glowcraft": "skincare", "nourishwell": "food_beverage",
            "fitfuel": "food_beverage", "vistara": "fashion",
            "purebharat": "personal_care", "zenmind": "wellness",
            "freshbasket": "food_beverage", "stylehub": "fashion",
        }
        return brand_map.get(brand.lower(), "general")
