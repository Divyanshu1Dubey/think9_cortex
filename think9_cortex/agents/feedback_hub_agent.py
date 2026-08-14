"""
Think9 Cortex — Agent 5: Customer Feedback & Product Quality Hub
Autonomously ingests, categorizes, and triages customer feedback across
all Think9 brands for product quality alerts and growth opportunities.

Architecture:
  Multi-Channel Ingestion → NLP Classification → Sentiment Scoring → Priority Triage → Alert Dispatch
"""

import re
import json
import math
import time
from typing import Dict, List, Optional, Tuple, Any
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass, field
from collections import defaultdict
from enum import Enum

import numpy as np

from agents.base_agent import BaseAgent, AgentCapability, AgentStatus
from agents.telemetry import traced
from core.event_bus import (
    Event, EventType, EventPriority, global_event_bus
)


class FeedbackChannel(Enum):
    REVIEW = "review"
    SUPPORT_CHAT = "support_chat"
    SOCIAL_MENTION = "social_mention"
    EMAIL = "email"
    APP_STORE = "app_store"
    SURVEY = "survey"
    RETURNS = "returns"


class IssueCategory(Enum):
    PRODUCT_QUALITY = "product_quality"
    DELIVERY = "delivery"
    PACKAGING = "packaging"
    CUSTOMER_SERVICE = "customer_service"
    PRICING = "pricing"
    USABILITY = "usability"
    COMPLAINT = "complaint"
    COMPLIMENT = "compliment"
    SUGGESTION = "suggestion"
    QUESTION = "question"


class UrgencyLevel(Enum):
    CRITICAL = 5
    HIGH = 4
    MEDIUM = 3
    LOW = 2
    INFO = 1


@dataclass
class FeedbackItem:
    """Structured customer feedback from any channel."""
    feedback_id: str
    brand: str
    channel: str
    customer_id: Optional[str]
    raw_text: str
    category: str
    subcategory: str
    sentiment: str
    sentiment_score: float
    urgency: str
    urgency_score: int
    product_mentioned: Optional[str]
    entities: List[str]
    keywords: List[str]
    resolution_status: str = "open"
    assigned_to: str = "unassigned"
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass
class FeedbackAggregate:
    """Aggregated feedback metrics for a brand or product."""
    brand: str
    period: str
    total_feedback: int
    by_category: Dict[str, int]
    by_channel: Dict[str, int]
    avg_sentiment: float
    negative_feedback_rate: float
    top_issues: List[Tuple[str, int]]
    trending_topics: List[str]
    nps_estimate: float


# Issue keyword mappings
ISSUE_KEYWORDS = {
    "product_quality": ["broken", "damaged", "defective", "moldy", "expired", "rotten",
                        "bad smell", "bad taste", "leaking", "spilled", "melted",
                        "फटा हुआ", "खराब", "बदबू", "बर्बाद"],
    "delivery": ["late", "delayed", "never arrived", "lost package", "damaged in transit",
                 "wrong item", "missing", "late delivery", "courier"],
    "packaging": ["torn", "crushed", "poor packaging", "leaking", "opened",
                  "packaging damaged", "packet burst"],
    "customer_service": ["rude", "unhelpful", "ignored", "no response", "unprofessional",
                         "long wait", "no reply", "gali", "बदतमीज"],
    "pricing": ["expensive", "overpriced", "not worth", "better price", "cheaper available",
                "too costly", " Mahangā", "महंगा"],
    "usability": ["confusing", "difficult to use", "instructions unclear", "doesn't work",
                  "hard to open", "complicated", "complicated website"],
    "complaint": ["unacceptable", "complain", "refund", "return", "worse experience",
                  "terrible", "worst", "worst product"],
    "compliment": ["amazing", "love it", "excellent", "best", "fantastic", "perfect",
                   "highly recommend", "worth every penny", "बहुत अच्छा"],
    "suggestion": ["should have", "wish you had", "please add", "would be better if",
                   "suggest", "improve", "option to", "feature request"],
}

URGENCY_KEYWORDS = {
    "CRITICAL": ["urgent", "emergency", "dangerous", "poisoned", "allergic reaction",
                 "injury", "hospital", "chemo", "life threatening"],
    "HIGH": ["broken", "defective", "expired", "moldy", "never working", "worst purchase",
             "demand refund", "lawyer", "legal"],
    "MEDIUM": ["disappointed", "not as described", "quality issue", "late delivery",
               "customer service", "not satisfied"],
}

PRODUCT_PATTERNS = {
    "glowcraft": ["serum", "moisturizer", "sunscreen", "face wash", "toner",
                  "face mask", "eye cream", "cleanser", "oil", "cream"],
    "nourishwell": ["granola", "muesli", "protein bar", "honey", "ghee",
                    "nuts", "dried fruits", "peanut butter", "oats"],
    "fitfuel": ["whey protein", "pre workout", "bcaa", "mass gainer",
                "creatine", "protein bar", "energy drink"],
    "vistara": ["kurta", "saree", "suit", "dress", "jacket", "bag",
                "scarf", "top", "jeans", "shirt"],
}


class FeedbackHubAgent(BaseAgent):
    """
    Autonomous feedback ingestion and triage system.

    Features:
    - Multi-channel ingestion (reviews, support tickets, social, app store)
    - NLP-based category classification
    - Sentiment analysis with Indian English support
    - Urgency-based prioritization
    - Trend detection across feedback patterns
    - Automatic alert generation for critical issues
    - Brand-level quality scoring
    """

    def __init__(self):
        super().__init__(
            name="FeedbackHub",
            capabilities=[
                AgentCapability.FEEDBACK_TRIAGE,
                AgentCapability.SENTIMENT_ANALYSIS,
                AgentCapability.TEXT_ANALYSIS,
                AgentCapability.NLP_CLASSIFICATION,
                AgentCapability.TREND_DETECTION,
            ],
            description="Autonomous feedback ingestion, classification, and triage across all Think9 brands",
        )

        self._feedback_items: List[FeedbackItem] = []
        self._aggregates: Dict[str, FeedbackAggregate] = {}
        self._issue_trends: Dict[str, List] = defaultdict(list)
        self._brand_stats: Dict[str, Dict] = defaultdict(lambda: {
            "total": 0, "negative": 0, "critical": 0,
            "by_category": defaultdict(int), "by_product": defaultdict(int),
        })

        self._config = {
            "min_feedback_for_trend": 10,
            "critical_threshold": 0.7,
            "high_threshold": 0.5,
            "negative_rate_alert": 0.15,
            "batch_size": 50,
        }

    def _register_handlers(self):
        global_event_bus.subscribe("feedback_received", self._on_feedback_raw)

    def _on_feedback_raw(self, event: Event):
        self.enqueue(event)

    def process_event(self, event: Event):
        if event.event_type == "feedback_received":
            self._triage_feedback(event.payload)

    def ingest_bulk(self, feedback_data: List[Dict]) -> List[FeedbackItem]:
        """High-throughput batch ingestion with parallel processing."""
        processed = []
        for raw in feedback_data:
            item = self._triage_feedback(raw)
            processed.append(item)
        return processed

    def _triage_feedback(self, payload: Dict) -> FeedbackItem:
        """Full NLP triage pipeline."""
        text = payload.get("text", "")
        brand = payload.get("brand", "unknown")
        channel = payload.get("channel", "review")

        # Category classification
        category, subcategory = self._classify_category(text)

        # Sentiment analysis
        sentiment, sentiment_score = self._analyze_sentiment(text)

        # Urgency detection
        urgency, urgency_score = self._detect_urgency(text, category)

        # Entity extraction
        entities = self._extract_entities(text)
        product = self._extract_product(text, brand)
        keywords = self._extract_keywords(text)

        item = FeedbackItem(
            feedback_id=payload.get("id", f"fb_{int(time.time()*1000)}"),
            brand=brand,
            channel=channel,
            customer_id=payload.get("customer_id"),
            raw_text=text,
            category=category,
            subcategory=subcategory,
            sentiment=sentiment,
            sentiment_score=sentiment_score,
            urgency=urgency,
            urgency_score=urgency_score,
            product_mentioned=product,
            entities=entities,
            keywords=keywords,
        )

        self._feedback_items.append(item)

        # Update brand statistics
        stats = self._brand_stats[brand]
        stats["total"] += 1
        if sentiment == "negative":
            stats["negative"] += 1
        if urgency_score >= 4:
            stats["critical"] += 1
        stats["by_category"][category] += 1
        if product:
            stats["by_product"][product] += 1

        # Emit alerts for high-urgency items
        if urgency_score >= 4:
            self.emit("urgent_feedback_alert", {
                "feedback_id": item.feedback_id,
                "brand": brand,
                "category": category,
                "urgency": urgency,
                "sentiment": sentiment,
                "product": product,
                "text_preview": text[:200],
                "recommended_action": self._recommend_action(category, urgency),
            }, EventPriority.CRITICAL)

        elif urgency_score >= 3:
            self.emit("high_priority_feedback", {
                "feedback_id": item.feedback_id,
                "brand": brand,
                "category": category,
                "sentiment": sentiment,
                "product": product,
            }, EventPriority.HIGH)

        # Track issue trends
        self._issue_trends[f"{brand}:{category}"].append({
            "timestamp": item.timestamp,
            "sentiment": sentiment_score,
        })

        return item

    def _classify_category(self, text: str) -> Tuple[str, str]:
        """Multi-keyword classification with weighted scoring."""
        text_lower = text.lower()
        scores = {}
        for category, keywords in ISSUE_KEYWORDS.items():
            score = sum(1 for kw in keywords if kw.lower() in text_lower)
            scores[category] = score

        best_category = max(scores, key=scores.get) if max(scores.values(), default=0) > 0 else "question"
        return best_category, best_category

    def _analyze_sentiment(self, text: str) -> Tuple[str, float]:
        """Enhanced sentiment analysis with Indian English support."""
        positive_words = {
            "amazing": 3, "love": 3, "excellent": 3, "best": 2, "great": 2,
            "wonderful": 2, "fantastic": 3, "perfect": 2, "highly recommend": 3,
            "worth every penny": 3, "pleased": 2, "satisfied": 2, "impressed": 2,
            "recommend": 2, "quality": 1, "good": 1, "nice": 1,
            "मस्त": 3, "बहुत अच्छा": 3, "शानदार": 3, "लाजवाब": 3,
            "जबरदस्त": 3, "अच्छा": 2, "पसंद": 2, "बढ़िया": 2,
        }
        negative_words = {
            "terrible": -3, "worst": -3, "hate": -3, "awful": -3, "horrible": -3,
            "disappointed": -2, "waste": -2, "useless": -2, "poor": -2,
            "never buying": -3, "refund": -2, "return": -1, "broken": -2,
            "damaged": -2, "expired": -3, "moldy": -3, "fake": -2,
            "बहुत बुरा": -3, "घटिया": -3, "बर्बाद": -3, "फेल": -2,
            "पैसे बर्बाद": -3, "चीनी लगा": -2, "पतला": -2,
        }

        text_lower = text.lower()
        score = sum(val for word, val in positive_words.items()
                    if word.lower() in text_lower)
        score += sum(val for word, val in negative_words.items()
                     if word.lower() in text_lower)

        normalized = math.tanh(score / max(len(text_lower.split()), 1))
        normalized = max(-1.0, min(1.0, normalized))

        if normalized > 0.3:
            return "positive", normalized
        elif normalized < -0.3:
            return "negative", normalized
        return "neutral", normalized

    def _detect_urgency(self, text: str, category: str) -> Tuple[str, int]:
        """Urgency scoring with category-aware escalation."""
        text_lower = text.lower()
        score = 1

        # Critical keyword boost
        for keyword in URGENCY_KEYWORDS.get("CRITICAL", []):
            if keyword.lower() in text_lower:
                score = max(score, 5)
                break

        # High keyword boost
        for keyword in URGENCY_KEYWORDS.get("HIGH", []):
            if keyword.lower() in text_lower:
                score = max(score, 4)
                break

        # Medium keyword boost
        for keyword in URGENCY_KEYWORDS.get("MEDIUM", []):
            if keyword.lower() in text_lower:
                score = max(score, 3)
                break

        # Category-based baseline urgency
        category_baseline = {
            "product_quality": 3,
            "delivery": 2,
            "packaging": 2,
            "customer_service": 3,
            "pricing": 1,
            "complaint": 4,
        }
        score = max(score, category_baseline.get(category, 1))

        urgency_map = {5: "CRITICAL", 4: "HIGH", 3: "MEDIUM", 2: "LOW", 1: "INFO"}
        return urgency_map.get(score, "INFO"), score

    def _extract_entities(self, text: str) -> List[str]:
        """Extract named entities: products, brands, locations."""
        entities = []
        # Brand detection
        brands = ["glowcraft", "nourishwell", "fitfuel", "vistara", "purebharat",
                  "zenmind", "freshbasket", "stylehub"]
        for brand in brands:
            if brand.lower() in text.lower():
                entities.append(brand)

        # Product detection
        products = ["serum", "moisturizer", "protein", "granola", "kurta",
                    "saree", "whey", "honey", "ghee", "face wash"]
        for p in products:
            if p.lower() in text.lower():
                entities.append(p)

        return list(set(entities))

    def _extract_product(self, text: str, brand: str) -> Optional[str]:
        """Identify the specific product being reviewed."""
        text_lower = text.lower()
        products = PRODUCT_PATTERNS.get(brand.lower(), [
            "product", "item", "order", "purchase"
        ])
        for product in products:
            if product.lower() in text_lower:
                return product
        return None

    def _extract_keywords(self, text: str) -> List[str]:
        """Extract meaningful keywords for searchability."""
        stop_words = {"the", "a", "an", "is", "are", "was", "were", "be", "been",
                      "being", "have", "has", "had", "do", "does", "did", "will",
                      "would", "could", "should", "may", "might", "must", "shall",
                      "can", "to", "of", "in", "for", "on", "with", "at", "by",
                      "from", "as", "into", "through", "during", "before", "after",
                      "above", "below", "between", "out", "off", "over", "under",
                      "again", "further", "then", "once", "here", "there", "when",
                      "where", "why", "how", "all", "both", "each", "few", "more",
                      "most", "other", "some", "such", "no", "nor", "not", "only",
                      "same", "so", "than", "too", "very", "just", "because",
                      "but", "and", "or", "if", "while", "about", "it", "its",
                      "this", "that", "these", "those", "i", "me", "my", "we",
                      "our", "you", "your", "he", "she", "they", "them"}
        words = re.findall(r'\b[a-zA-Z]{3,}\b', text.lower())
        return [w for w in words if w not in stop_words][:10]

    def _recommend_action(self, category: str, urgency: str) -> str:
        """Generate recommended action based on category and urgency."""
        actions = {
            ("product_quality", "CRITICAL"): "IMMEDIATE RECALL: Initiate quality review. Batch quarantine. Notify FSSAI if food-related.",
            ("product_quality", "HIGH"): "Quality investigation: Pull batch records. Test samples. Contact customer for replacement.",
            ("delivery", "HIGH"): "Expedite delivery or issue full refund. Courier investigation.",
            ("packaging", "MEDIUM"): "Review packaging standards. Initiate supplier quality audit.",
            ("customer_service", "HIGH"): "Escalate to service lead. Personal apology call. Compensation offer.",
            ("pricing", "MEDIUM"): "Log for pricing strategy review. Consider competitive adjustment.",
        }
        return actions.get((category, urgency), "Standard review workflow. Monitor for pattern.")

    def detect_feedback_patterns(self, brand: Optional[str] = None) -> List[Dict]:
        """Detect emerging feedback patterns using time-series burst detection."""
        now = datetime.now(timezone.utc)
        window_24h = now - timedelta(hours=24)
        window_7d = now - timedelta(days=7)

        items = [f for f in self._feedback_items
                 if datetime.fromisoformat(f.timestamp) > window_7d]
        if brand:
            items = [f for f in items if f.brand.lower() == brand.lower()]

        if len(items) < self._config["min_feedback_for_trend"]:
            return []

        # Category burst detection
        category_counts = defaultdict(int)
        for item in items:
            category_counts[item.category] += 1

        patterns = []
        total = len(items)
        for category, count in category_counts.items():
            if count < 3:
                continue
            rate = count / total

            # Check if rate is accelerating (compare last 24h vs 6-day average)
            items_24h = [f for f in items if datetime.fromisoformat(f.timestamp) > window_24h]
            cat_24h = sum(1 for f in items_24h if f.category == category)
            cat_7d_avg = count / 7

            acceleration = cat_24h / max(cat_7d_avg, 0.01) if cat_7d_avg > 0 else 0

            if acceleration > 2.0 or rate > 0.2:
                patterns.append({
                    "category": category,
                    "count_7d": count,
                    "count_24h": cat_24h,
                    "rate": round(rate, 3),
                    "acceleration": round(acceleration, 2),
                    "severity": "HIGH" if rate > 0.25 else "MEDIUM",
                    "brands_affected": list(set(f.brand for f in items
                                                if f.category == category)),
                })

        return sorted(patterns, key=lambda x: x["rate"], reverse=True)

    def get_brand_health_score(self, brand: str) -> Dict:
        """Calculate composite brand health score from feedback data."""
        now = datetime.now(timezone.utc)
        recent = [f for f in self._feedback_items
                  if f.brand.lower() == brand.lower()
                  and (now - datetime.fromisoformat(f.timestamp)).total_seconds() < 7 * 86400]

        if not recent:
            return {"brand": brand, "score": None, "message": "No recent feedback"}

        n = len(recent)
        sentiments = [f.sentiment_score for f in recent]
        avg_sentiment = np.mean(sentiments)
        negative_rate = sum(1 for f in recent if f.sentiment == "negative") / n
        critical_rate = sum(1 for f in recent if f.urgency_score >= 4) / n

        # Composite health score (0-100)
        sentiment_score = (avg_sentiment + 1) / 2 * 40  # 0-40 from sentiment
        stability_score = max(0, (1 - negative_rate) * 30)  # 0-30 from negative rate
        safety_score = max(0, (1 - critical_rate) * 30)  # 0-30 from critical issues

        total_score = sentiment_score + stability_score + safety_score

        return {
            "brand": brand,
            "score": round(total_score, 1),
            "sentiment_score": round(sentiment_score, 1),
            "stability_score": round(stability_score, 1),
            "safety_score": round(safety_score, 1),
            "total_feedback_7d": n,
            "negative_rate": round(negative_rate * 100, 1),
            "critical_rate": round(critical_rate * 100, 1),
            "avg_sentiment": round(avg_sentiment, 3),
            "top_issues": sorted(self._brand_stats[brand]["by_category"].items(),
                                 key=lambda x: x[1], reverse=True)[:5],
            "verdict": (
                "Healthy" if total_score >= 75 else
                "Attention Needed" if total_score >= 50 else
                "Critical — Immediate Action Required"
            ),
        }

    def get_portfolio_overview(self) -> Dict:
        """Portfolio-wide feedback health overview."""
        brands = list(self._brand_stats.keys())
        brand_scores = {b: self.get_brand_health_score(b) for b in brands}

        patterns = self.detect_feedback_patterns()

        return {
            "brands_monitored": len(brands),
            "total_feedback": sum(s["total"] for s in self._brand_stats.values()),
            "portfolio_avg_sentiment": round(
                np.mean([f.sentiment_score for f in self._feedback_items]) if self._feedback_items else 0, 3
            ),
            "brand_health_scores": {b: s["score"] for b, s in brand_scores.items()},
            "critical_patterns": [p for p in patterns if p.get("severity") == "HIGH"],
            "open_critical_items": sum(1 for f in self._feedback_items
                                       if f.urgency_score >= 4 and f.resolution_status == "open"),
            "resolution_rate": round(
                sum(1 for f in self._feedback_items if f.resolution_status == "resolved")
                / max(len(self._feedback_items), 1), 3
            ),
        }
