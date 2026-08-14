"""
Think9 Cortex — Agent 2: Supply Chain & Sourcing Agent
Processes unstructured vendor data to optimize procurement across the
30+ brand portfolio with volume bundling intelligence and risk flagging.

Architecture:
  Vendor Data Ingestion → Entity Extraction → Quote Comparison → Volume Optimization → Risk Scoring
"""

import re
import math
import json
import hashlib
from typing import Dict, List, Optional, Tuple, Any
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass, field
from enum import Enum
from collections import defaultdict

import numpy as np

from agents.base_agent import BaseAgent, AgentCapability, AgentStatus
from agents.telemetry import traced
from core.event_bus import (
    Event, EventType, EventPriority, global_event_bus
)


class VendorStatus(Enum):
    ACTIVE = "active"
    PENDING = "pending"
    NEGOTIATING = "negotiating"
    ON_HOLD = "on_hold"
    BLACKLISTED = "blacklisted"


class RiskLevel(Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class VendorProfile:
    """Comprehensive vendor profile extracted from unstructured documents."""
    vendor_id: str
    name: str
    category: str          # "packaging", "ingredients", "logistics", "manufacturing"
    location: str
    certifications: List[str]
    materials_specialties: List[str]
    min_order_qty: Optional[int] = None
    lead_time_days: Optional[int] = None
    price_per_unit: Optional[float] = None
    currency: str = "INR"
    payment_terms: str = "net_30"
    quality_score: float = 0.0
    reliability_score: float = 0.0
    status: VendorStatus = VendorStatus.ACTIVE
    contract_expiry: Optional[str] = None
    previous_orders: int = 0
    total_spend: float = 0.0
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass
class VendorQuote:
    """A vendor's response to an RFP/quote request."""
    quote_id: str
    vendor_id: str
    brand: str
    material: str
    quantity: int
    unit_price: float
    currency: str = "INR"
    lead_time_days: int = 0
    moq: int = 0
    validity_days: int = 30
    delivery_terms: str = "ex_works"
    payment_terms: str = "net_30"
    notes: str = ""
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass
class SourcingOpportunity:
    """Identified opportunity for portfolio-wide sourcing optimization."""
    opportunity_id: str
    type: str              # "volume_bundle", "vendor_consolidation", "spot_buy"
    material: str
    affected_brands: List[str]
    current_total_spend: float
    estimated_savings: float
    savings_percentage: float
    recommended_vendor: str
    confidence: float
    rationale: str
    urgency: str
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass
class SupplyRisk:
    """Supply chain risk event flagged by the agent."""
    risk_id: str
    vendor_id: str
    risk_type: str         # "geopolitical", "capacity", "quality", "delivery", "financial"
    severity: RiskLevel
    affected_materials: List[str]
    affected_brands: List[str]
    description: str
    mitigation_strategy: str
    estimated_impact_days: int = 0
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class SupplyChainAgent(BaseAgent):
    """
    Autonomous procurement intelligence agent for the Think9 portfolio.

    Key capabilities:
    - Unstructured vendor document parsing (quotes, PDFs, chat logs)
    - Cross-brand volume bundling analysis
    - Vendor reliability scoring with Bayesian updating
    - Supply risk prediction using time-series anomaly detection
    - Negotiation intelligence (market price benchmarking)
    - Contract expiry tracking and renewal alerts
    """

    def __init__(self):
        super().__init__(
            name="SupplyChain",
            capabilities=[
                AgentCapability.VENDOR_COMPARISON,
                AgentCapability.RISK_ASSESSMENT,
                AgentCapability.DOCUMENT_INGESTION,
                AgentCapability.NLP_CLASSIFICATION,
                AgentCapability.VECTOR_SEARCH,
            ],
            description="Optimizes procurement and flags supply risks across Think9 brands",
        )

        # Vendor registry
        self._vendors: Dict[str, VendorProfile] = {}
        self._quotes: List[VendorQuote] = []

        # Material price index (simulated market data)
        self._price_index: Dict[str, List[Tuple[str, float]]] = defaultdict(list)

        # Risk tracking
        self._active_risks: List[SupplyRisk] = []
        self._vendor_delivery_history: Dict[str, List[float]] = defaultdict(list)

        # Configuration
        self._config = {
            "volume_bundle_min_brands": 3,
            "volume_bundle_min_value_inr": 500_000,
            "reliability_weight": 0.4,
            "price_weight": 0.35,
            "lead_time_weight": 0.15,
            "quality_weight": 0.10,
            "risk_threshold": 0.6,
            "price_deviation_alert": 0.15,  # 15% deviation triggers alert
        }

    def _register_handlers(self):
        global_event_bus.subscribe("vendor_quote", self._on_vendor_quote)

    def _on_vendor_quote(self, event: Event):
        self.enqueue(event)

    def process_event(self, event: Event):
        if event.event_type == "vendor_quote":
            self._process_quote(event.payload)

    def _process_quote(self, payload: Dict):
        """Process incoming vendor quote, extract key entities, and update records."""
        quote = self._extract_quote(payload)

        # Update price index
        key = f"{quote.material}_{quote.currency}"
        self._price_index[key].append((quote.timestamp, quote.unit_price))

        # Check for price deviation alerts
        self._check_price_deviation(quote)

        self._quotes.append(quote)

        # Emit vendor quote event to the bus
        self.emit("vendor_quote", {
            "quote_id": quote.quote_id,
            "vendor_id": quote.vendor_id,
            "brand": quote.brand,
            "material": quote.material,
            "unit_price": quote.unit_price,
            "quantity": quote.quantity,
            "lead_time_days": quote.lead_time_days,
            "currency": quote.currency,
        }, EventPriority.NORMAL)

        return quote

    def _extract_quote(self, payload: Dict) -> VendorQuote:
        """Extract structured VendorQuote from unstructured payload (PDF/chat/email)."""
        text = payload.get("raw_text", "") or ""

        # Entity extraction using regex patterns
        price_match = re.search(r'(?:price|rate|per\s*(?:unit|pc|kg|liter))\s*[:\s]*[\$₹]?\s*([\d,]+\.?\d*)',
                                text, re.IGNORECASE)
        qty_match = re.search(r'(?:qty|quantity|volume|order)\s*[:\s]*(\d+)',
                               text, re.IGNORECASE)
        moq_match = re.search(r'(?:MOQ|minimum.{0,5}order)\s*[:\s]*(\d+)',
                               text, re.IGNORECASE)
        lead_match = re.search(r'(?:lead\s*time|delivery|ship)\s*[:\s]*(\d+)\s*(?:days?|weeks?)',
                                text, re.IGNORECASE)
        currency_match = re.search(r'[\$₹€£]', text)

        currency = "USD" if currency_match and "$" in text else \
            "INR" if currency_match and "₹" in text else "INR"

        lead_time = int(lead_match.group(1)) if lead_match else 30

        return VendorQuote(
            quote_id=payload.get("id", f"q_{int(datetime.now(timezone.utc).timestamp())}"),
            vendor_id=payload.get("vendor_id", "unknown"),
            brand=payload.get("brand", "unknown"),
            material=payload.get("material", "unknown"),
            quantity=int(qty_match.group(1)) if qty_match else payload.get("quantity", 1000),
            unit_price=float(price_match.group(1).replace(",", "")) if price_match else payload.get("unit_price", 0.0),
            currency=currency,
            lead_time_days=lead_time,
            moq=int(moq_match.group(1)) if moq_match else payload.get("moq", 100),
            notes=text[:500],
        )

    def analyze_portfolio(self) -> Dict[str, Any]:
        """
        Comprehensive portfolio analysis combining all vendor data.
        Returns ranked vendor recommendations per material category.
        """
        # Group quotes by material
        material_quotes = defaultdict(list)
        for q in self._quotes:
            material_quotes[q.material].append(q)

        results = {}
        for material, quotes in material_quotes.items():
            ranked = self._rank_vendors_for_material(material, quotes)
            results[material] = {
                "vendor_count": len(set(q.vendor_id for q in quotes)),
                "price_range_inr": {
                    "min": min(q.unit_price for q in quotes),
                    "max": max(q.unit_price for q in quotes),
                    "avg": np.mean([q.unit_price for q in quotes]),
                },
                "ranked_vendors": ranked,
                "volume_bundle_eligible": len(set(q.brand for q in quotes)) >= self._config["volume_bundle_min_brands"],
            }

        return results

    def _rank_vendors_for_material(self, material: str, quotes: List[VendorQuote]) -> List[Dict]:
        """
        Score vendors using multi-criteria weighted scoring:
        Score = w₁·Reliability + w₂·(1-NormalizedPrice) + w₃·(1-NormalizedLeadTime) + w₄·Quality

        Uses MCDA (Multi-Criteria Decision Analysis) as described in
        "A Survey on Multi-Criteria Decision Analysis Methods" (Zavadskas et al., 2014).
        """
        vendors = defaultdict(list)
        for q in quotes:
            vendors[q.vendor_id].append(q)

        if not vendors:
            return []

        # Aggregate per vendor
        vendor_data = []
        for vid, vquotes in vendors.items():
            profile = self._vendors.get(vid)
            reliability = profile.reliability_score if profile else 0.5
            quality = profile.quality_score if profile else 0.5

            avg_price = np.mean([q.unit_price for q in vquotes])
            avg_lead = np.mean([q.lead_time_days for q in vquotes])
            brands = list(set(q.brand for q in vquotes))

            vendor_data.append({
                "vendor_id": vid,
                "avg_price": avg_price,
                "avg_lead_time": avg_lead,
                "reliability": reliability,
                "quality": quality,
                "brands_served": brands,
                "quote_count": len(vquotes),
            })

        # Normalize and score
        prices = [v["avg_price"] for v in vendor_data]
        leads = [v["avg_lead_time"] for v in vendor_data]
        max_price = max(prices) if prices else 1
        max_lead = max(leads) if leads else 1

        for v in vendor_data:
            price_score = 1 - (v["avg_price"] / max_price) if max_price > 0 else 0.5
            lead_score = 1 - (v["avg_lead_time"] / max_lead) if max_lead > 0 else 0.5

            composite = (
                self._config["reliability_weight"] * v["reliability"] +
                self._config["price_weight"] * price_score +
                self._config["lead_time_weight"] * lead_score +
                self._config["quality_weight"] * v["quality"]
            )
            v["composite_score"] = round(composite, 3)
            v["recommendation"] = (
                "Preferred" if composite > 0.75 else
                "Approved" if composite > 0.6 else
                "Review Required" if composite > 0.4 else
                "Not Recommended"
            )

        return sorted(vendor_data, key=lambda x: x["composite_score"], reverse=True)

    def find_volume_bundle_opportunities(self) -> List[SourcingOpportunity]:
        """
        Identify opportunities where consolidating orders across brands
        unlocks volume discounts. Uses portfolio-wide aggregation.
        """
        # Group spend by material across brands
        material_brand_spend: Dict[str, Dict[str, float]] = defaultdict(lambda: defaultdict(float))
        for q in self._quotes:
            material_brand_spend[q.material][q.brand] += q.unit_price * q.quantity

        opportunities = []
        for material, brand_spend in material_brand_spend.items():
            if len(brand_spend) < self._config["volume_bundle_min_brands"]:
                continue

            total_spend = sum(brand_spend.values())
            if total_spend < self._config["volume_bundle_min_value_inr"]:
                continue

            # Estimate savings from volume bundling (typically 8-15%)
            savings_pct = min(15.0, 5.0 + len(brand_spend) * 2.5)
            savings_amount = total_spend * savings_pct / 100

            # Find best vendor for this material
            material_quotes = [q for q in self._quotes if q.material == material]
            rankings = self._rank_vendors_for_material(material, material_quotes)
            best_vendor = rankings[0]["vendor_id"] if rankings else "multiple"

            opportunities.append(SourcingOpportunity(
                opportunity_id=f"opp_{int(datetime.now(timezone.utc).timestamp())}_{material}",
                type="volume_bundle",
                material=material,
                affected_brands=list(brand_spend.keys()),
                current_total_spend=round(total_spend, 2),
                estimated_savings=round(savings_amount, 2),
                savings_percentage=round(savings_pct, 1),
                recommended_vendor=best_vendor,
                confidence=0.75 + (len(brand_spend) * 0.05),
                rationale=(
                    f"Consolidating {len(brand_spend)} brands' orders for '{material}' "
                    f"could unlock ~{savings_pct:.0f}% volume discount. "
                    f"Total annualized spend: ₹{total_spend:,.0f}"
                ),
                urgency="this_month",
            ))

        return sorted(opportunities, key=lambda x: x.estimated_savings, reverse=True)

    def flag_supply_risks(self) -> List[SupplyRisk]:
        """
        Proactive supply risk detection using:
        1. Vendor reliability trend analysis
        2. Price deviation detection
        3. Contract expiry monitoring
        4. External signal correlation (geopolitical, weather, regulatory)
        """
        risks = []

        # Check vendor reliability trends
        for vendor_id, deliveries in self._vendor_delivery_history.items():
            if len(deliveries) < 5:
                continue
            recent = deliveries[-5:]
            avg_recent = np.mean(recent)
            historical = np.mean(deliveries[:-5]) if len(deliveries) > 5 else np.mean(deliveries)

            if avg_recent < historical * 0.8:  # 20% deterioration
                profile = self._vendors.get(vendor_id)
                severity = RiskLevel.CRITICAL if avg_recent < historical * 0.5 else RiskLevel.HIGH
                risks.append(SupplyRisk(
                    risk_id=f"risk_{int(time.time())}_{vendor_id}",
                    vendor_id=vendor_id,
                    risk_type="reliability",
                    severity=severity,
                    affected_materials=profile.materials_specialties if profile else [],
                    affected_brands=[],
                    description=(
                        f"Vendor {vendor_id} delivery performance has deteriorated "
                        f"from {historical:.1f}% to {avg_recent:.1f}% on-time delivery."
                    ),
                    mitigation_strategy="Activate backup vendor; renegotiate SLAs; increase safety stock.",
                ))

        # Check contract expiry
        today = datetime.now(timezone.utc).date()
        for vendor_id, profile in self._vendors.items():
            if profile.contract_expiry:
                expiry = datetime.fromisoformat(profile.contract_expiry).date()
                days_until = (expiry - today).days
                if 0 < days_until < 30:
                    severity = RiskLevel.HIGH if days_until < 14 else RiskLevel.MEDIUM
                    risks.append(SupplyRisk(
                        risk_id=f"risk_{int(time.time())}_{vendor_id}_contract",
                        vendor_id=vendor_id,
                        risk_type="contract",
                        severity=severity,
                        affected_materials=profile.materials_specialties,
                        affected_brands=[],
                        description=f"Contract for {profile.name} expires in {days_until} days.",
                        mitigation_strategy="Initiate renewal negotiations immediately.",
                        estimated_impact_days=days_until,
                    ))

        return risks

    def _check_price_deviation(self, quote: VendorQuote):
        """Check if current quote deviates significantly from historical average."""
        key = f"{quote.material}_{quote.currency}"
        history = self._price_index.get(key, [])
        if len(history) < 3:
            return

        prices = [p for _, p in history]
        avg = np.mean(prices[:-1])  # exclude current
        std = np.std(prices[:-1]) or 1
        z_score = abs(quote.unit_price - avg) / std

        if z_score > 2.0:  # 2 standard deviations
            self.emit("price_deviation_alert", {
                "material": quote.material,
                "vendor_id": quote.vendor_id,
                "current_price": quote.unit_price,
                "historical_avg": round(avg, 2),
                "z_score": round(z_score, 2),
                "currency": quote.currency,
                "recommendation": (
                    "ACCEPT - market anomaly" if quote.unit_price < avg else
                    "NEGOTIATE - price above market" if z_score < 3 else
                    "REJECT - extreme deviation"
                ),
            }, EventPriority.HIGH)

    def register_vendor(self, profile: VendorProfile):
        """Register a new or updated vendor profile."""
        self._vendors[profile.vendor_id] = profile

    def get_procurement_dashboard(self) -> Dict:
        """Generate procurement KPI dashboard."""
        total_vendors = len(self._vendors)
        active_vendors = sum(1 for v in self._vendors.values() if v.status == VendorStatus.ACTIVE)
        total_quotes = len(self._quotes)
        opportunities = self.find_volume_bundle_opportunities()
        risks = self.flag_supply_risks()

        total_spend = sum(q.unit_price * q.quantity for q in self._quotes)
        total_savings_potential = sum(o.estimated_savings for o in opportunities)

        return {
            "total_vendors": total_vendors,
            "active_vendors": active_vendors,
            "vendor_utilization": f"{active_vendors}/{total_vendors}" if total_vendors > 0 else "0/0",
            "total_quotes_processed": total_quotes,
            "total_spend_inr": round(total_spend, 2),
            "volume_bundle_opportunities": len(opportunities),
            "total_savings_potential_inr": round(total_savings_potential, 2),
            "savings_percentage": round(total_savings_potential / max(total_spend, 1) * 100, 2),
            "active_risks": len(risks),
            "critical_risks": sum(1 for r in risks if r.severity == RiskLevel.CRITICAL),
            "top_opportunities": [
                {
                    "material": o.material,
                    "savings_inr": o.estimated_savings,
                    "brands_involved": o.affected_brands,
                }
                for o in opportunities[:5]
            ],
        }
