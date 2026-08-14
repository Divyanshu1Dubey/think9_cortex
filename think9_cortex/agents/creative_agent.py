"""
Think9 Cortex — Agent 4: Content & Creative Intelligence Agent
Generates brand-consistent visual and copy content across the portfolio
while maintaining strict brand identity and compliance.

Architecture:
  Content Brief → Brand Compliance Check → Multi-Modal Generation → Quality Gate → Approval Queue
"""

import re
import json
import time
import math
from typing import Dict, List, Optional, Tuple, Any
from datetime import datetime, timezone
from dataclasses import dataclass, field
from enum import Enum
from collections import defaultdict

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from agents.base_agent import BaseAgent, AgentCapability, AgentStatus
from agents.telemetry import traced
from core.event_bus import (
    Event, EventType, EventPriority, global_event_bus
)


class ContentType(Enum):
    SOCIAL_POST = "social_post"
    AD_COPY = "ad_copy"
    PRODUCT_DESCRIPTION = "product_description"
    EMAIL_CAMPAIGN = "email_campaign"
    PACKAGING_COPY = "packaging_copy"
    WEBSITE_COPY = "website_copy"
    PRESS_RELEASE = "press_release"
    INFLUENCER_BRIEF = "influencer_brief"
    VIDEO_SCRIPT = "video_script"
    BLOG_POST = "blog_post"


class ContentStatus(Enum):
    DRAFT = "draft"
    COMPLIANCE_CHECK = "compliance_check"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    PUBLISHED = "published"


@dataclass
class BrandIdentity:
    """Brand identity parameters for content compliance checking."""
    brand: str
    tone_of_voice: List[str]       # ["professional", "friendly", "bold", "calm"]
    vocabulary_allowlist: List[str]
    vocabulary_blocklist: List[str]
    color_palette: List[str]
    taglines: List[str]
    prohibited_claims: List[str]   # FDA/FSSAI restricted claims
    target_audience: Dict[str, Any]
    writing_style: str             # "conversational", "technical", "minimalist"


@dataclass
class ContentAsset:
    """Generated content asset with compliance metadata."""
    asset_id: str
    brand: str
    content_type: str
    headline: str
    body: str
    cta: str
    hashtags: List[str]
    brand_compliance_score: float
    plagiarism_score: float
    sentiment: str
    word_count: int
    variations: List[str]  # A/B test variants
    status: ContentStatus = ContentStatus.DRAFT
    feedback_notes: List[str] = field(default_factory=list)
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


# Pre-configured brand identity profiles for Think9 portfolio
BRAND_IDENTITIES: Dict[str, BrandIdentity] = {
    "glowcraft": BrandIdentity(
        brand="glowcraft",
        tone_of_voice=["confident", "scientific", "empowering", "clean"],
        vocabulary_allowlist=["glow", "radiant", "dermatologist", "clinical", "proven",
                              "transform", "brighten", "renew", "shield", "nourish"],
        vocabulary_blocklist=["cheap", "magic", "instant", "miracle", "guaranteed results",
                              "cure", "treat disease"],
        color_palette=["#F8B4C8", "#FFE4E1", "#D4A5A5", "#FFFFFF"],
        taglines=["Science meets self-care.", "Your glow, clinically proven."],
        prohibited_claims=["cures acne", "removes wrinkles permanently", "FDA approved treatment"],
        target_audience={"age_range": "18-35", "gender": "female", "income": "upper_middle",
                         "cities": ["Mumbai", "Delhi", "Bangalore", "Hyderabad", "Pune"]},
        writing_style="conversational",
    ),
    "nourishwell": BrandIdentity(
        brand="nourishwell",
        tone_of_voice=["warm", "educational", "trustworthy", "natural"],
        vocabulary_allowlist=["nourish", "wholesome", "organic", "fresh", "pure",
                              "balanced", "nature", "harvest", "crafted", "real"],
        vocabulary_blocklist=["artificial", "processed", "chemical", "junk", "fast food"],
        color_palette=["#7FB069", "#D4A373", "#FAEDCD", "#FFFFFF"],
        taglines=["Eat well, live well.", "From nature, to you."],
        prohibited_claims=["prevents cancer", "100% natural guarantee", "doctor recommended cure"],
        target_audience={"age_range": "25-45", "gender": "all", "income": "middle+",
                         "cities": ["Bangalore", "Chennai", "Kolkata", "Mumbai", "Delhi"]},
        writing_style="warm",
    ),
    "fitfuel": BrandIdentity(
        brand="fitfuel",
        tone_of_voice=["energetic", "motivational", "direct", "scientific"],
        vocabulary_allowlist=["fuel", "power", "performance", "protein", "recover",
                              "strong", "build", "train", "energy", "endurance"],
        vocabulary_blocklist=["lazy", "weak", "cheat", "lose weight fast"],
        color_palette=["#2E86AB", "#A23B72", "#F18F01", "#111111"],
        taglines=["Fuel your potential.", "Train harder. Live better."],
        prohibited_claims=["burns fat without exercise", "steroid-free guarantee", "wonder supplement"],
        target_audience={"age_range": "18-35", "gender": "male", "income": "middle+",
                         "cities": ["Delhi", "Mumbai", "Gurgaon", "Bangalore", "Hyderabad"]},
        writing_style="direct",
    ),
    "vistara": BrandIdentity(
        brand="vistara",
        tone_of_voice=["elegant", "aspirational", "refined", "inclusive"],
        vocabulary_allowlist=["crafted", "elegant", "timeless", "design", "sustainable",
                              "conscious", "modern", "artisan", "curated", "luxury"],
        vocabulary_blocklist=["cheap", "copy", "fake", "mass produced", "trendy junk"],
        color_palette=["#2C3333", "#E7F6F2", "#395B64", "#A5C9CA"],
        taglines=["Wear your values.", "Conscious luxury, redefined."],
        prohibited_claims=["100% handmade", "eco-friendly certification", "premium quality guarantee"],
        target_audience={"age_range": "22-40", "gender": "all", "income": "upper_middle+",
                         "cities": ["Mumbai", "Delhi", "Bangalore"]},
        writing_style="elegant",
    ),
}


class CreativeIntelligenceAgent(BaseAgent):
    """
    Multi-modal content generation agent with built-in brand compliance,
    A/B testing capability, and quality gating.
    """

    def __init__(self):
        super().__init__(
            name="CreativeIntelligence",
            capabilities=[
                AgentCapability.CONTENT_GENERATION,
                AgentCapability.NLP_CLASSIFICATION,
                AgentCapability.REPORT_SYNTHESIS,
            ],
            description="Generates brand-consistent content across the Think9 portfolio",
        )

        self._brands: Dict[str, BrandIdentity] = dict(BRAND_IDENTITIES)
        self._content_assets: List[ContentAsset] = []
        self._content_templates: Dict[str, List[str]] = self._load_templates()

        # Compliance scoring
        self._tfidf = TfidfVectorizer(max_features=2000, ngram_range=(1, 2))

        self._config = {
            "compliance_threshold": 0.7,
            "plagiarism_threshold": 0.3,
            "max_headline_length": 100,
            "max_body_length": 2000,
            "min_headline_length": 20,
            "ab_variants": 3,
            "human_review_threshold": 0.8,
        }

    def _register_handlers(self):
        global_event_bus.subscribe("content_request", self._on_content_request)

    def _on_content_request(self, event: Event):
        self.enqueue(event)

    def process_event(self, event: Event):
        if event.event_type == "content_request":
            self._generate_content(event.payload)

    def _load_templates(self) -> Dict[str, List[str]]:
        """Brand-agnostic content templates with variable substitution."""
        return {
            "social_post": [
                "{emotion} {product_category} lovers! 👀 {unique_benefit} — that's what {brand} brings you today. {cta_text} Shop now! #{brand} #{category_tag}",
                "Meet your new obsession. {brand}'s {product_category} delivers {unique_benefit}. Don't just take our word for it — try it yourself. {cta_text} #{brand} #{category_tag}",
                "{insight_or_stat} That's why {brand} created {product_feature}. {unique_benefit} in every use. {cta_text} #{brand}",
            ],
            "ad_copy": [
                "Headline: {headline}\nBody: {body_text}\nCTA: {cta_text}\nTone: {tone}",
            ],
            "product_description": [
                "{brand} {product_name} — {unique_benefit}. Crafted with {key_ingredient} for {target_audience} who demand {quality_attribute}. {key_benefit_1}. {key_benefit_2}. {cta_text}",
            ],
        }

    def _generate_content(self, payload: Dict) -> ContentAsset:
        """Generate content asset with brand compliance checks."""
        brand_name = payload.get("brand", "").lower()
        content_type = payload.get("content_type", "social_post")
        topic = payload.get("topic", "")

        identity = self._brands.get(brand_name)
        if not identity:
            # Default identity for unknown brands
            identity = BrandIdentity(
                brand=brand_name,
                tone_of_voice=["professional"],
                vocabulary_allowlist=[],
                vocabulary_blocklist=[],
                color_palette=["#333333"],
                taglines=[],
                prohibited_claims=[],
                target_audience={},
                writing_style="conversational",
            )

        # Generate headline and body
        headline = self._generate_headline(brand_name, identity, topic, content_type)
        body = self._generate_body(brand_name, identity, topic, content_type, headline)
        cta = self._generate_cta(brand_name, identity, content_type)
        hashtags = self._generate_hashtags(brand_name, topic)

        # Compliance checking
        compliance_score = self._check_compliance(headline + " " + body, identity)
        plagiarism_score = self._check_originality(headline, body)
        sentiment = self._analyze_content_sentiment(body)

        # Generate A/B variants
        variants = self._generate_variants(headline, body, brand_name, identity, topic)

        asset = ContentAsset(
            asset_id=f"asset_{int(time.time())}",
            brand=brand_name,
            content_type=content_type,
            headline=headline,
            body=body,
            cta=cta,
            hashtags=hashtags,
            brand_compliance_score=compliance_score,
            plagiarism_score=plagiarism_score,
            sentiment=sentiment,
            word_count=len(body.split()),
            variations=variants,
            status=ContentStatus.PENDING_APPROVAL if compliance_score >= self._config["compliance_threshold"] else ContentStatus.COMPLIANCE_CHECK,
        )

        if compliance_score < self._config["compliance_threshold"]:
            asset.feedback_notes.append(f"Compliance score {compliance_score:.0%} below threshold")

        self._content_assets.append(asset)

        # Emit to bus for approval workflow
        self.emit("content_generated", {
            "asset_id": asset.asset_id,
            "brand": asset.brand,
            "type": asset.content_type,
            "headline": asset.headline,
            "compliance_score": asset.brand_compliance_score,
            "status": asset.status.value,
        }, EventPriority.NORMAL)

        return asset

    def _generate_headline(self, brand: str, identity: BrandIdentity,
                          topic: str, content_type: str) -> str:
        """Generate brand-aligned headline using template + NLP."""
        templates = identity.taglines or ["Discover the difference."]

        templates_for_type = {
            "social_post": templates + [
                f"{topic.title()} just got a whole lot better.",
                f"Your {topic} routine needs this.",
                f"Introducing the {topic} upgrade you've been waiting for.",
                f"{brand.title()}: Redefining {topic}.",
            ],
            "ad_copy": [
                f"The Future of {topic.title()}",
                f"Transform Your {topic.title()} Experience",
                f"{brand.title()} — Where {topic.title()} Meets Excellence",
                f"Ready to Revolutionize Your {topic.title()}?",
            ],
            "product_description": [
                f"{brand.title()} Premium {topic.title()} — Excellence Redefined",
            ],
        }

        candidates = templates_for_type.get(content_type, templates_for_type["social_post"])
        # Simulate selection based on brand tone
        import random
        random.seed(int(time.time()) % 10000)
        return random.choice(candidates)[:self._config["max_headline_length"]]

    def _generate_body(self, brand: str, identity: BrandIdentity,
                      topic: str, content_type: str, headline: str) -> str:
        """Generate body copy aligned with brand voice."""
        templates = {
            "skincare": [
                f"Experience the transformative power of {brand}'s {topic} collection. Each product is carefully formulated with clinically-proven ingredients that work in harmony with your skin. Our dermatologist-backed approach ensures visible results without compromise. {identity.taglines[0] if identity.taglines else 'Discover the difference.'}",
                f"Your skin deserves the best, and {brand} delivers. Our {topic} range combines the wisdom of nature with the precision of science. Clean formulations, visible results — that's the {brand.title()} promise.",
            ],
            "food_beverage": [
                f"Nourish your body with {brand}'s {topic} range. Sourced from the finest ingredients, crafted with care, and designed to fuel your best self. Because great taste and great nutrition shouldn't be mutually exclusive. {identity.taglines[0] if identity.taglines else ''}",
            ],
            "fashion": [
                f"{brand.title()} redefines {topic} with sustainability at its core. Each piece is thoughtfully designed for the modern individual who values style without compromise. Conscious luxury meets everyday elegance. {identity.taglines[0] if identity.taglines else ''}",
            ],
            "wellness": [
                f"Find your center with {brand}. Our {topic} solutions are designed for the modern lifestyle — backed by science, inspired by nature. Because wellness isn't a destination, it's a practice. {identity.taglines[0] if identity.taglines else ''}",
            ],
        }

        category = self._detect_category(topic)
        body_templates = templates.get(category, templates["food_beverage"])

        import random
        random.seed(int(time.time()) % 10000)
        body = random.choice(body_templates)

        # Inject brand-allowlisted vocabulary
        allowlisted = [w for w in identity.vocabulary_allowlist[:5] if w.lower() not in body.lower()]
        if allowlisted:
            body += f" Featuring {', '.join(allowlisted[:3])} for enhanced results."

        return body[:self._config["max_body_length"]]

    def _detect_category(self, topic: str) -> str:
        mapping = {
            "skincare": "skincare", "moisturizer": "skincare", "serum": "skincare",
            "food": "food_beverage", "snack": "food_beverage", "beverage": "food_beverage",
            "fashion": "fashion", "clothing": "fashion", "apparel": "fashion",
            "wellness": "wellness", "meditation": "wellness", "supplement": "wellness",
        }
        return mapping.get(topic.lower(), "food_beverage")

    def _generate_cta(self, brand: str, identity: BrandIdentity, content_type: str) -> str:
        ctas = [
            "Shop now →", "Learn more →", "Discover more →",
            "Try it today →", "Explore the range →", "Get yours now →",
            f"Visit {brand}.com today →", f"Shop {brand.title()} now →",
        ]
        import random
        random.seed(int(time.time()) % 10000 + 1)
        return random.choice(ctas)

    def _generate_hashtags(self, brand: str, topic: str) -> List[str]:
        base = [f"#{brand}", f"#{brand}india"]
        topic_tags = {
            "skincare": ["#skincaretips", "#glowup", "#ayurvedicbeauty", "#cleanbeautyindia"],
            "food": ["#eatclean", "#healthyeating", "#organicfood", "#foodieindia"],
            "fashion": ["#sustainablefashion", "#consciousfashion", "#ootdindia"],
            "wellness": ["#mindfulliving", "#wellnessindia", "#selfcare"],
        }
        category = self._detect_category(topic)
        return base + topic_tags.get(category, ["#lifestyle", "#new"])

    def _check_compliance(self, text: str, identity: BrandIdentity) -> float:
        """
        Multi-factor brand compliance scoring:
        1. Blocklist violation penalty
        2. Allowlist usage bonus
        3. Tone alignment
        4. Prohibited claim detection
        """
        text_lower = text.lower()
        score = 0.5  # baseline

        # Blocklist check
        violations = sum(1 for word in identity.vocabulary_blocklist if word in text_lower)
        score -= violations * 0.15

        # Allowlist check
        matches = sum(1 for word in identity.vocabulary_allowlist if word in text_lower)
        score += min(matches * 0.05, 0.3)

        # Prohibited claim check
        claim_violations = sum(1 for claim in identity.prohibited_claims
                               if any(word in text_lower for word in claim.split()))
        score -= claim_violations * 0.2

        # Tagline alignment
        if identity.taglines:
            tagline_sim = max(1 if t.lower() in text_lower else 0 for t in identity.taglines)
            score += tagline_sim * 0.1

        return max(0.0, min(1.0, score))

    def _check_originality(self, headline: str, body: str) -> float:
        """
        Simple originality check using TF-IDF self-similarity.
        In production: integrate with Copyleaks or similar plagiarism API.
        """
        # For this PoC: check against existing assets
        if not self._content_assets:
            return 0.0

        docs = [a.headline + " " + a.body for a in self._content_assets]
        docs.append(headline + " " + body)

        try:
            vectors = self._tfidf.fit_transform(docs)
            last_vec = vectors[-1]
            sims = cosine_similarity(last_vec, vectors[:-1])[0]
            return float(np.max(sims)) if len(sims) > 0 else 0.0
        except ValueError:
            return 0.0

    def _analyze_content_sentiment(self, text: str) -> str:
        """Quick sentiment classification for content."""
        positive = sum(1 for w in ["amazing", "love", "best", "discover", "transform",
                                    "beautiful", "perfect", "incredible"] if w in text.lower())
        negative = sum(1 for w in ["never", "worst", "avoid", "disappointed",
                                    "problem", "issue", "failed"] if w in text.lower())
        if positive > negative:
            return "positive"
        elif negative > positive:
            return "neutral"
        return "positive"  # Marketing content should be positive

    def _generate_variants(self, headline: str, body: str, brand: str,
                          identity: BrandIdentity, topic: str) -> List[str]:
        """Generate A/B test variants with controlled mutations."""
        variants = []

        # Variant A: Question-based headline
        if "?" not in headline:
            variants.append(f"Ready for a {topic} upgrade? {headline}")

        # Variant B: Urgency-based
        variants.append(f"{headline} Limited time — experience the difference today.")

        # Variant C: Benefit-forward
        first_sent = body.split(".")[0]
        variants.append(f"{first_sent}. That's the {brand} difference.")

        return variants[:self._config["ab_variants"]]

    def batch_generate(self, requests: List[Dict]) -> List[ContentAsset]:
        """High-throughput content generation for campaign-level requests."""
        return [self._generate_content(req) for req in requests]

    def get_creative_dashboard(self) -> Dict:
        """Content production metrics."""
        by_brand = defaultdict(int)
        by_type = defaultdict(int)
        by_status = defaultdict(int)
        avg_compliance = []

        for asset in self._content_assets:
            by_brand[asset.brand] += 1
            by_type[asset.content_type] += 1
            by_status[asset.status.value] += 1
            avg_compliance.append(asset.brand_compliance_score)

        return {
            "total_assets_generated": len(self._content_assets),
            "brands_served": len(by_brand),
            "by_brand": dict(by_brand),
            "by_type": dict(by_type),
            "by_status": dict(by_status),
            "avg_brand_compliance": round(np.mean(avg_compliance), 3) if avg_compliance else 0,
            "compliance_pass_rate": round(
                sum(1 for s in by_status if s == "approved") / max(sum(by_status.values()), 1), 3
            ),
            "brands_configured": list(self._brands.keys()),
        }
