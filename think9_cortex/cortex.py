"""
Think9 Cortex — Main Orchestrator
Coordinates all agents, manages lifecycle, and provides the unified API layer.
"""

import json
import time
import logging
import random
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional
from dataclasses import dataclass, field, asdict

import numpy as np

from core.event_bus import EventBus, Event, EventType, EventPriority, global_event_bus
from agents.base_agent import BaseAgent, AgentCapability
from agents.consumer_intel_agent import ConsumerIntelligenceAgent
from agents.supply_chain_agent import SupplyChainAgent
from agents.decision_velocity_agent import DecisionVelocityAgent
from agents.creative_agent import CreativeIntelligenceAgent
from agents.feedback_hub_agent import FeedbackHubAgent


logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s: %(message)s")
logger = logging.getLogger("Think9Cortex")


@dataclass
class CortexConfig:
    """Global configuration for the Think9 Cortex system."""
    think9_brands: List[str] = field(default_factory=lambda: [
        "glowcraft", "nourishwell", "fitfuel", "vistara", "purebharat",
        "zenmind", "freshbasket", "stylehub", "mindfulmeals", "pureghee",
        "wellnesswonders", "beautybloom", "nutriflow", "ecowear", "dailyfuel",
        "soulfood", "bodycraft", "mindbody", "earthpure", "livgreen",
        "purepantry", "skinlabs", "fitdaily", "earthstyle", "mindfuel",
        "nourishbox", "purewell", "glownatural", "energize", "zenliving",
    ])
    brand_categories: Dict[str, str] = field(default_factory=lambda: {
        "glowcraft": "skincare", "nourishwell": "food_beverage",
        "fitfuel": "food_beverage", "vistara": "fashion",
        "purebharat": "personal_care", "zenmind": "wellness",
        "freshbasket": "food_beverage", "stylehub": "fashion",
        "mindfulmeals": "food_beverage", "pureghee": "food_beverage",
        "wellnesswonders": "wellness", "beautybloom": "skincare",
        "nutriflow": "food_beverage", "ecowear": "fashion",
        "dailyfuel": "food_beverage", "soulfood": "food_beverage",
        "bodycraft": "personal_care", "mindbody": "wellness",
        "earthpure": "personal_care", "livgreen": "wellness",
        "purepantry": "food_beverage", "skinlabs": "skincare",
        "fitdaily": "food_beverage", "earthstyle": "fashion",
        "mindfuel": "wellness", "nourishbox": "food_beverage",
        "purewell": "wellness", "glownatural": "skincare",
        "energize": "food_beverage", "zenliving": "wellness",
    })
    event_bus_ttl: int = 300
    health_check_interval: int = 30
    simulation_speed: float = 1.0


class Think9Cortex:
    """
    Main orchestrator for the Think9 Cortex multi-agent system.
    Coordinates 5 specialized agents through an event-driven architecture.

    System Design Principles:
    - Event-driven loose coupling (agents communicate only via EventBus)
    - Each agent owns its domain — no shared mutable state
    - Progressive disclosure — agents only receive events they subscribed to
    - Circuit breaker pattern — agents fail independently without cascading
    - Observability-first — every operation is traced and measured
    """

    def __init__(self, config: CortexConfig = None):
        self.config = config or CortexConfig()
        self._agents: Dict[str, BaseAgent] = {}
        self._started_at: Optional[str] = None
        self._event_log: List[Dict] = []

    def register_agent(self, agent: BaseAgent):
        """Register and configure an agent."""
        self._agents[agent.agent_id] = agent
        logger.info(f"Registered agent: {agent.name} ({agent.agent_id})")

    def initialize(self):
        """Create and register all agents."""
        logger.info("Initializing Think9 Cortex...")

        agents = [
            ConsumerIntelligenceAgent(),
            SupplyChainAgent(),
            DecisionVelocityAgent(),
            CreativeIntelligenceAgent(),
            FeedbackHubAgent(),
        ]

        for agent in agents:
            self.register_agent(agent)

        logger.info(f"Cortex initialized with {len(self._agents)} agents")
        return self

    def start(self):
        """Start all agents and the event bus."""
        logger.info("Starting Think9 Cortex system...")
        self._started_at = datetime.now(timezone.utc).isoformat()

        global_event_bus.start()

        for agent_id, agent in self._agents.items():
            agent.start()
            logger.info(f"Agent {agent.name} started")

        logger.info("All agents operational. Think9 Cortex is live.")
        return self

    def stop(self):
        """Graceful shutdown."""
        logger.info("Shutting down Think9 Cortex...")
        # 1. Stop bus dispatch — it will drain remaining events
        global_event_bus.stop()
        global_event_bus.drain(timeout=3.0)
        # 2. Give agents a moment to process enqueued events
        time.sleep(0.5)
        # 3. Stop all agents
        for agent in self._agents.values():
            agent.stop()
        logger.info("Shutdown complete.")

    def get_system_status(self) -> Dict:
        """Comprehensive system health report."""
        agent_statuses = {}
        for aid, agent in self._agents.items():
            agent_statuses[aid] = agent.get_health()

        bus_metrics = global_event_bus.get_metrics()

        return {
            "system_name": "Think9 Cortex",
            "version": "1.0.0",
            "started_at": self._started_at,
            "uptime_seconds": (
                (datetime.now(timezone.utc) - datetime.fromisoformat(self._started_at)).total_seconds()
                if self._started_at else 0
            ),
            "agents": agent_statuses,
            "event_bus": bus_metrics,
            "total_agents": len(self._agents),
            "healthy_agents": sum(
                1 for a in agent_statuses.values()
                if a["status"] in ("idle", "processing", "waiting_input")
            ),
        }

    def run_full_pipeline_demo(self) -> Dict:
        """
        Execute a full end-to-end demo of all capabilities:
        1. Consumer Intelligence: Ingest signals → Detect trends → Generate insights
        2. Supply Chain: Process vendor quotes → Find volume bundles → Flag risks
        3. Decision Velocity: Ingest knowledge → Semantic query → Decision support
        4. Creative Intelligence: Content requests → Brand-compliant generation
        5. Feedback Hub: Triage feedback → Alert dispatch → Pattern detection
        """
        logger.info("=" * 60)
        logger.info("THINK9 CORTEX — FULL PIPELINE DEMO")
        logger.info("=" * 60)

        results = {}

        # ===== STEP 1: Consumer Intelligence Pipeline =====
        logger.info("\n[STEP 1] Consumer Intelligence Pipeline")
        ci_agent = self._agents.get("consumerintelligence")
        if not ci_agent:
            for a in self._agents.values():
                if a.name == "ConsumerIntelligence":
                    ci_agent = a
        if ci_agent:
            sample_signals = self._generate_sample_signals(50)
            ci_agent.ingest_bulk_signals(sample_signals)
            trends = ci_agent.detect_trends(24)
            pulse = ci_agent.get_market_pulse()
            results["consumer_intelligence"] = {
                "signals_ingested": len(sample_signals),
                "trends_detected": len(trends),
                "top_trend": trends[0] if trends else None,
                "market_pulse": pulse,
            }
            logger.info(f"  → {len(sample_signals)} signals ingested, {len(trends)} trends detected")
            if trends:
                logger.info(f"  → Top trend: {trends[0]['topic']} (burst: {trends[0]['burst_score']:.2f})")

        # ===== STEP 2: Supply Chain Pipeline =====
        logger.info("\n[STEP 2] Supply Chain Pipeline")
        sc_agent = self._agents.get("supplychain")
        if not sc_agent:
            for a in self._agents.values():
                if a.name == "SupplyChain":
                    sc_agent = a
        if sc_agent:
            sample_quotes = self._generate_sample_quotes(30)
            for quote_data in sample_quotes:
                sc_agent._process_quote(quote_data)

            portfolio = sc_agent.analyze_portfolio()
            opportunities = sc_agent.find_volume_bundle_opportunities()
            risks = sc_agent.flag_supply_risks()
            dashboard = sc_agent.get_procurement_dashboard()
            results["supply_chain"] = {
                "quotes_processed": len(sample_quotes),
                "materials_tracked": len(portfolio),
                "volume_bundle_opportunities": len(opportunities),
                "total_savings_potential_inr": dashboard.get("total_savings_potential_inr", 0),
                "active_risks": len(risks),
            }
            logger.info(f"  → {len(sample_quotes)} quotes processed across {len(portfolio)} materials")
            if opportunities:
                logger.info(f"  → Top opportunity: {opportunities[0].material} — "
                           f"₹{opportunities[0].estimated_savings:,.0f} savings")

        # ===== STEP 3: Decision Velocity Pipeline =====
        logger.info("\n[STEP 3] Decision Velocity — Institutional Memory")
        dv_agent = self._agents.get("decisionvelocity")
        if not dv_agent:
            for a in self._agents.values():
                if a.name == "DecisionVelocity":
                    dv_agent = a
        if dv_agent:
            sample_docs = self._generate_sample_documents(15)
            for doc_data in sample_docs:
                dv_agent._ingest_document(doc_data)

            # Test queries
            queries = [
                "What was our pricing strategy for the Glowcraft launch?",
                "Legal requirements for cosmetic product claims in India",
                "Vendor selection criteria for packaging suppliers",
                "Q3 brand growth targets and performance review",
            ]

            query_results = []
            for q in queries:
                result = dv_agent.query(q, top_k=3)
                query_results.append({
                    "query": q,
                    "docs_found": len(result.relevant_docs),
                    "confidence": result.confidence,
                    "recommendation": result.recommended_action[:150],
                })

            stats = dv_agent.get_knowledge_stats()
            results["decision_velocity"] = {
                "documents_indexed": stats["total_documents"],
                "queries_tested": len(queries),
                "query_results": query_results,
                "vocabulary_size": stats.get("vocabulary_size", 0),
            }
            logger.info(f"  → {stats['total_documents']} documents indexed")
            logger.info(f"  → {len(queries)} queries executed with avg confidence: "
                       f"{np.mean([r['confidence'] for r in query_results]):.2f}")

        # ===== STEP 4: Creative Intelligence Pipeline =====
        logger.info("\n[STEP4] Creative Intelligence Pipeline")
        creative_agent = self._agents.get("creativeintelligence")
        if not creative_agent:
            for a in self._agents.values():
                if a.name == "CreativeIntelligence":
                    creative_agent = a
        if creative_agent:
            content_requests = [
                {"brand": "glowcraft", "content_type": "social_post", "topic": "skincare"},
                {"brand": "nourishwell", "content_type": "social_post", "topic": "organic food"},
                {"brand": "fitfuel", "content_type": "social_post", "topic": "protein supplements"},
                {"brand": "vistara", "content_type": "product_description", "topic": "sustainable fashion"},
                {"brand": "zenmind", "content_type": "ad_copy", "topic": "wellness supplements"},
                {"brand": "glowcraft", "content_type": "email_campaign", "topic": "sunscreen launch"},
                {"brand": "freshbasket", "content_type": "social_post", "topic": "healthy snacks"},
                {"brand": "stylehub", "content_type": "social_post", "topic": "winter collection"},
            ]

            assets = creative_agent.batch_generate(content_requests)
            dashboard = creative_agent.get_creative_dashboard()
            results["creative_intelligence"] = {
                "assets_generated": len(assets),
                "avg_compliance": dashboard.get("avg_brand_compliance", 0),
                "pass_rate": dashboard.get("compliance_pass_rate", 0),
                "brands_served": dashboard.get("brands_served", 0),
                "sample_assets": [
                    {
                        "brand": a.brand,
                        "headline": a.headline,
                        "compliance": a.brand_compliance_score,
                        "status": a.status.value,
                    }
                    for a in assets[:3]
                ],
            }
            logger.info(f"  → {len(assets)} content assets generated")
            logger.info(f"  → Avg brand compliance: {dashboard.get('avg_brand_compliance', 0):.0%}")

        # ===== STEP 5: Feedback Hub Pipeline =====
        logger.info("\n[STEP 5] Feedback Hub Pipeline")
        fb_agent = self._agents.get("feedbackhub")
        if not fb_agent:
            for a in self._agents.values():
                if a.name == "FeedbackHub":
                    fb_agent = a
        if fb_agent:
            sample_feedback = self._generate_sample_feedback(60)
            fb_agent.ingest_bulk(sample_feedback)

            patterns = fb_agent.detect_feedback_patterns()
            overview = fb_agent.get_portfolio_overview()

            # Get brand health for a few brands
            health_checks = {}
            for brand in ["glowcraft", "nourishwell", "fitfuel", "vistara"]:
                health_checks[brand] = fb_agent.get_brand_health_score(brand)

            results["feedback_hub"] = {
                "feedback_ingested": len(sample_feedback),
                "patterns_detected": len(patterns),
                "top_patterns": patterns[:3] if patterns else [],
                "portfolio_overview": overview,
                "brand_health_checks": health_checks,
            }
            logger.info(f"  → {len(sample_feedback)} feedback items triaged")
            if patterns:
                logger.info(f"  → Top pattern: {patterns[0]['category']} "
                           f"(acceleration: {patterns[0]['acceleration']}x)")

        # ===== CROSS-AGENT EVENT FLOW =====
        logger.info("\n[CROSS-AGENT] Event Flow Summary")
        # Wait briefly for async event dispatch before collecting metrics
        time.sleep(2)
        bus_metrics = global_event_bus.get_metrics()
        results["system_metrics"] = {
            "events_published": bus_metrics["events_published"],
            "events_delivered": bus_metrics["events_delivered"],
            "avg_latency_ms": round(bus_metrics["avg_latency_ms"], 2),
            "events_dropped": bus_metrics["events_dropped"],
        }
        logger.info(f"  → {bus_metrics['events_published']} events published")
        logger.info(f"  → {bus_metrics['events_delivered']} events delivered")
        logger.info(f"  → Avg dispatch latency: {bus_metrics['avg_latency_ms']:.2f}ms")

        logger.info("\n" + "=" * 60)
        logger.info("DEMO COMPLETE")
        logger.info("=" * 60)

        return results

    # ===== DATA GENERATION (Simulated Real-World Data) =====
    def _generate_sample_signals(self, count: int) -> List[Dict]:
        """Generate realistic consumer signals for the Indian market."""
        import random
        random.seed(42)

        brands_categories = {
            "glowcraft": "skincare", "beautybloom": "skincare", "skinlabs": "skincare",
            "nourishwell": "food_beverage", "freshbasket": "food_beverage",
            "fitfuel": "food_beverage", "dailyfuel": "food_beverage", "nutriflow": "food_beverage",
            "vistara": "fashion", "stylehub": "fashion", "ecowear": "fashion", "earthstyle": "fashion",
            "zenmind": "wellness", "purewell": "wellness", "livgreen": "wellness",
        }

        signal_templates = {
            "skincare": {
                "positive": [
                    "Loving the new {product} from {brand}! My skin has never been more radiant.",
                    "Finally a sunscreen that doesn't leave a white cast. {brand} you've nailed it.",
                    "The ayurvedic formulation in {brand}'s serum is incredible. Visible results in 2 weeks!",
                    "Switched to {brand} and my acne has cleared up so much. Dermatologist recommended!",
                    "{brand}'s niacinamide serum is a game changer. Porcelain skin goals achieved!",
                    "बहुत अच्छा product hai {brand} का। मेरी त्वचा बहुत soft हो गई है।",
                    "{brand} sunscreen SPF 50 is the best thing I bought this year. No breakouts!",
                    "Clean beauty at its finest — {brand}'s ingredient list is everything.",
                    "जबरदस्त glow मिल रही है {brand} के products से। Highly recommended!",
                    "The fermentation technology in {brand}'s products is next level science.",
                ],
                "negative": [
                    "The {product} from {brand} broke me out so badly. Disappointed.",
                    "{brand} sunscreen leaves such a heavy white cast. Not suitable for Indian skin tones.",
                    "The serum caused irritation on my sensitive skin. Not as gentle as advertised.",
                    "Overhyped product. The moisturizer from {brand} feels greasy in humid Mumbai weather.",
                    "Expected better quality for the price. The packaging was also damaged.",
                ],
                "neutral": [
                    "Has anyone tried {brand}'s new retinol product? Curious about reviews.",
                    "Comparing {brand} vs other organic skincare brands. Which is better?",
                    "Just ordered the {product} from {brand}. Will review after 2 weeks.",
                ],
            },
            "food_beverage": {
                "positive": [
                    "{brand}'s organic granola is my go-to breakfast now. So wholesome!",
                    "The protein bars from {brand} actually taste great. No chalky texture!",
                    "Love that {brand} uses millets — traditional grains meeting modern nutrition.",
                    "Finally a brand that gets Indian taste preferences. {brand} never disappoints!",
                    "The peanut butter from {brand} is the creamiest I've ever had. लाजवाब!",
                    "Switched to {brand} ghee and the taste difference in my cooking is noticeable.",
                ],
                "negative": [
                    "The protein bar from {brand} was too sweet for my taste. Needs improvement.",
                    "Expected better packaging. The {brand} granola packet arrived crushed.",
                    "Overpriced for the quantity. Other brands offer better value.",
                ],
                "neutral": [
                    "Has anyone compared {brand} vs other organic food brands?",
                    "Looking for healthy snack options. Thinking of trying {brand}.",
                ],
            },
            "fashion": {
                "positive": [
                    "The sustainable fabric quality from {brand} is outstanding. Worth every rupee!",
                    "Finally Indian fashion that's both stylish and eco-conscious. {brand} leading the way!",
                    "The {brand} kurta I ordered fits perfectly. Beautiful craftsmanship.",
                    "Love the minimalist aesthetic of {brand}. Sustainable fashion done right.",
                ],
                "negative": [
                    "The quality of {brand} clothing has gone down. Shrunk after one wash.",
                    "Expected better stitching for the price point. Disappointed with {brand}.",
                ],
                "neutral": [
                    "Thinking of ordering from {brand}. How's the sizing?",
                ],
            },
            "wellness": {
                "positive": [
                    "{brand}'s ashwagandha supplement has genuinely improved my sleep quality.",
                    "Finally a wellness brand that combines ancient wisdom with modern science. {brand}!",
                    "The mindfulness program from {brand} is helping with my anxiety. Grateful!",
                    "{brand} adaptogens are the real deal. Energy without the jitters.",
                ],
                "negative": [
                    "Didn't notice any effects from {brand}'s supplements. Maybe need longer?",
                    "The {brand} supplement caused stomach upset. Check with doctor first.",
                ],
                "neutral": [
                    "Looking for natural stress relief. Would {brand} help?",
                ],
            },
        }

        sources = ["instagram", "twitter", "amazon_review", "flipkart_review",
                   "google_review", "youtube_comment", "reddit_india"]
        regions = ["Mumbai", "Delhi", "Bangalore", "Hyderabad", "Chennai",
                   "Kolkata", "Pune", "Gurgaon", "Ahmedabad", "Jaipur"]

        signals = []
        products = {
            "skincare": ["serum", "moisturizer", "sunscreen", "face wash", "toner", "face mask"],
            "food_beverage": ["granola", "protein bar", "honey", "ghee", "peanut butter", "oats"],
            "fashion": ["kurta", "saree", "dress", "jacket", "bag", "scarf"],
            "wellness": ["ashwagandha", "supplement", "protein powder", "tea", "oil"],
        }

        for i in range(count):
            brand = random.choice(list(brands_categories.keys()))
            category = brands_categories[brand]
            templates = signal_templates.get(category, signal_templates["food_beverage"])
            sentiment = random.choices(["positive", "negative", "neutral"],
                                       weights=[0.65, 0.15, 0.20])[0]
            template_pool = templates.get(sentiment, templates["positive"])
            text = random.choice(template_pool).format(
                brand=brand, product=random.choice(products.get(category, ["product"]))
            )

            signals.append({
                "id": f"sig_{i}_{int(time.time()*1000)}",
                "source": random.choice(sources),
                "brand": brand,
                "category": category,
                "text": text,
                "region": random.choice(regions),
                "language": random.choices(["en", "hi", "en-hi"], weights=[0.7, 0.2, 0.1])[0],
                "engagement": random.randint(0, 500),
            })

        return signals

    def _generate_sample_quotes(self, count: int) -> List[Dict]:
        """Generate realistic vendor quote data."""
        import random
        random.seed(123)

        materials = [
            ("HDPE Bottle 100ml", "packaging", 0.85, 8.5),
            ("HDPE Bottle 200ml", "packaging", 0.95, 10.0),
            ("Pie Carton 250g", "packaging", 3.20, 25.0),
            ("Flexible Film Roll", "packaging", 150.0, 12.0),
            ("Aluminum Cap 28mm", "packaging", 0.45, 15.0),
            ("Organic Almonds", "ingredients", 280.0, 100.0),
            ("Whey Protein Isolate", "ingredients", 450.0, 7.0),
            ("Retinol 1% Base", "ingredients", 1200.0, 5.0),
            ("Hyaluronic Acid", "ingredients", 850.0, 5.0),
            ("Cotton Fabric GSM 180", "fabric", 185.0, 45.0),
            ("Viscose Fabric GSM 120", "fabric", 145.0, 30.0),
            ("Polyester Thread", "fabric", 85.0, 15.0),
            ("Ashwagandha Extract", "ingredients", 520.0, 10.0),
            ("Vitamin C Base", "ingredients", 680.0, 7.0),
        ]

        vendor_names = [
            "Packwell Industries", "GreenPack Solutions", "NatureSource Ingredients",
            "Bharat Chem Corp", "Pacific Trading Co", "IndoVend Suppliers",
            "TextileHub India", "SupplyMax Global", "RawMart Pvt Ltd",
            "ChemLink India", "EcoPack Solutions", "PrimeSource Materials",
        ]

        vendors = {name: f"vid_{i:03d}" for i, name in enumerate(vendor_names)}

        quotes = []
        for i in range(count):
            mat_name, mat_cat, base_price, base_lead = random.choice(materials)
            vendor = random.choice(vendor_names)

            # Add realistic price variation
            price = base_price * random.uniform(0.85, 1.15)
            lead_time = int(base_lead * random.uniform(0.8, 1.5))
            moq = random.choice([100, 500, 1000, 5000, 10000, 25000])
            quantity = moq * random.randint(1, 5)

            text = f"""
Vendor Quote #{i+1}
Vendor: {vendor}
Material: {mat_name}
Category: {mat_cat}
Price: ₹{price:.2f} per unit/kg
MOQ: {moq} units
Quoted Quantity: {quantity}
Lead Time: {lead_time} days
Payment Terms: Net 30
Delivery: Ex-Works Mumbai
Validity: 30 days
Notes: Quality certified. Regular supply assured.
""".strip()

            quotes.append({
                "id": f"q_{i}_{int(time.time()*1000)}",
                "vendor_id": vendors[vendor],
                "brand": random.choice(self.config.think9_brands[:10]),
                "material": mat_name,
                "raw_text": text,
                "unit_price": price,
                "quantity": quantity,
                "moq": moq,
                "vendor_name": vendor,
            })

        return quotes

    def _generate_sample_documents(self, count: int) -> List[Dict]:
        """Generate sample knowledge base documents."""
        doc_types = ["meeting_notes", "legal_playbook", "brand_history",
                     "operational_sop", "product_spec"]

        templates = [
            {
                "title": "Glowcraft Brand Launch Strategy — Q3 2025",
                "knowledge_type": "brand_history",
                "brand": "glowcraft",
                "content": """Glowcraft was launched in Q3 2025 as Think9's flagship skincare brand targeting
                the 18-35 urban Indian woman. The launch strategy focused on dermatologist-backed formulations
                with Ayurvedic ingredients. Key pillars: 1) Clinical credibility through dermatologist
                partnerships, 2) Content-driven acquisition via Instagram and YouTube, 3) D2C-first
                approach with Amazon/Flipkart expansion in Q1 2026. Initial pricing positioned at
                premium mass (₹299-₹899 range). Launch budget: ₹2.5 Cr across digital and influencer
                marketing. The brand achieved ₹50L GMV in first 3 months with 85% repeat purchase rate.
                Pricing strategy review scheduled for Q2 2026 based on competitive analysis.""",
                "author": "Brand Strategy Team",
            },
            {
                "title": "FSSAI Compliance Checklist — Cosmetic & Food Products",
                "knowledge_type": "legal_playbook",
                "brand": None,
                "content": """All cosmetic products must comply with FSSAI (Food Safety and Standards Authority
                of India) regulations under the Food Safety and Standards (Food Products) Regulations.
                Key requirements: 1) Product registration with FSSAI, 2) Labeling must include ingredient
                list in English and local language, 3) Net quantity declaration, 4) Manufacturing and
                expiry dates, 5) Name and address of manufacturer, 6) Batch number, 7) Maximum retail price.
                Prohibited claims: Products cannot claim to "treat," "cure," or "prevent" any disease.
                All claims must be substantiated with clinical data. Imported cosmetics require CDSCO
                (Central Drugs Standard Control Organization) approval.""",
                "author": "Legal & Compliance",
            },
            {
                "title": "NourishWell Vendor Onboarding SOP",
                "knowledge_type": "operational_sop",
                "brand": "nourishwell",
                "content": """Vendor onboarding process for NourishWell supply chain:
                Step 1: RFQ sent to minimum 3 vendors for each material category.
                Step 2: Vendor profile verification — certifications, capacity, past track record.
                Step 3: Price comparison using multi-criteria scoring (40% reliability, 35% price,
                15% lead time, 10% quality).
                Step 4: Volume bundling analysis across Think9 brands before final selection.
                Step 5: Contract negotiation with payment terms (Net 30 standard, Net 15 for
                strategic partners).
                Step 6: Quality audit at vendor facility.
                Step 7: Pilot order of 50% MOQ before full ramp-up.
                Minimum onboarding score: 0.60/1.00 composite score.""",
                "author": "Supply Chain — NourishWell",
            },
            {
                "title": "Q3 Portfolio Performance Review — Board Presentation",
                "knowledge_type": "financial_report",
                "brand": None,
                "content": """Think9 Portfolio Q3 2025 Summary:
                - Total Brands: 30 active, 5 in pre-launch
                - Aggregate GMV: ₹185 Cr (up 42% QoQ)
                - Top performers: Glowcraft (₹22 Cr), FitFuel (₹18 Cr), NourishWell (₹15 Cr)
                - Customer acquisition cost trending down: ₹450 → ₹380 (16% improvement)
                - D2C channels contributing 68% of revenue
                - Key insight: Content-driven acquisition 3x more efficient than performance ads
                - Bottleneck: Packaging supply constraints affecting 4 brands' launch timelines
                - Recommendation: Consolidate packaging vendors across portfolio for volume leverage
                - Next quarter priorities: 1) 3 new brand launches, 2) Retail expansion to 500 stores,
                3) AI infrastructure rollout (Think9 Cortex), 4) Content automation at scale""",
                "author": "CFO Office",
            },
            {
                "title": "Vistara Brand Positioning — Fashion Sustainability Playbook",
                "knowledge_type": "brand_history",
                "brand": "vistara",
                "content": """Vistara's positioning strategy centers on "conscious luxury" — the intersection
                of sustainable fashion and accessible design. Target customer: 22-40, upper-middle class,
                environmentally aware, values transparency. Product categories: 1) Sustainable basics
                (60% of range), 2) Statement pieces (25%), 3) Collaborations (15%). Key differentiators:
                - 100% traceable supply chain with blockchain verification
                - Carbon-neutral shipping as standard
                - Upcycled material collections
                - Transparent pricing (show cost breakdown)
                Marketing approach: Story-driven content, influencer partnerships with sustainable
                lifestyle creators, pop-up experiences in metro cities. Pricing: ₹1,500-₹8,000
                positioning as premium mass.""",
                "author": "Brand Strategy — Vistara",
            },
            {
                "title": "Competitor Analysis: The Indian D2C Landscape",
                "knowledge_type": "competitor_intel",
                "brand": None,
                "content": """Competitive landscape analysis for Think9 portfolio:
                1. Mamaearth: Skincare focus, ₹10K Cr+ valuation. Weakness: diluted positioning
                across too many categories.
                2. Sugar Cosmetics: Strong visual identity, youth-focused. Weakness: limited
                product innovation.
                3. Boat: Lifestyle brand mastery. Key lesson: aspirational branding + aggressive
                celebrity partnerships.
                4. Licious: Category dominance in fresh meat. Key lesson: supply chain excellence
                as moat.
                5. Bewakoof: Fashion with meme marketing. Key lesson: content-native brand building.
                Think9 advantage: Portfolio approach allows cross-brand learning and shared
                infrastructure costs. Opportunity: First mover in portfolio-level AI automation.""",
                "author": "Strategy & Insights",
            },
            {
                "title": "ZenMind Product Development Brief — Q4 2025",
                "knowledge_type": "product_spec",
                "brand": "zenmind",
                "content": """ZenMind Q4 product roadmap:
                1. Adaptogen Complex Capsules: Ashwagandha + Brahmi + Shankhpushpi blend.
                   Target: Stress management, sleep quality. Price: ₹599 for 60 capsules.
                2. Guided Meditation Audio Series: 21-day program, 10-min daily sessions.
                   Platform: Mobile app + WhatsApp integration. Price: Freemium model.
                3. Herbal Sleep Tea: Chamomile + Valerian + Tulsi blend. Target: Urban professionals
                   with sleep issues. Price: ₹349 for 30 tea bags.
                4. Mindfulness Journal: Guided journaling companion. Price: ₹299.
                Market validation: 78% of target audience (25-40, urban, working professionals)
                interested in holistic wellness solutions. Willingness to pay: ₹500-₹1000/month.""",
                "author": "Product — ZenMind",
            },
            {
                "title": "Packaging Vendor Evaluation — Q3 2025",
                "knowledge_type": "vendor_contract",
                "brand": None,
                "content": """Q3 packaging vendor evaluation across Think9 brands:
                Vendors evaluated: Packwell Industries, GreenPack Solutions, EcoPack Solutions,
                NaturePack India.
                Criteria: Price (35%), Quality (25%), Lead Time (15%), Reliability (15%),
                Sustainability credentials (10%).
                Rankings:
                1. GreenPack Solutions: 0.82 — best sustainability profile, competitive pricing
                2. Packwell Industries: 0.78 — lowest price, largest capacity
                3. EcoPack Solutions: 0.71 — good for specialty packaging, slower lead time
                4. NaturePack India: 0.65 — new vendor, promising but track record limited
                Recommendation: Primary vendor = GreenPack, Backup = Packwell.
                Volume bundling potential: ₹1.2 Cr annual spend across portfolio → 12% savings
                with dedicated contract.""",
                "author": "Supply Chain",
            },
        ]

        documents = []
        for i in range(count):
            template = templates[i % len(templates)]
            doc = {
                "id": f"doc_{i}_{int(time.time()*1000)}",
                "title": template["title"],
                "knowledge_type": template["knowledge_type"],
                "brand": template["brand"],
                "content": template["content"],
                "author": template["author"],
                "created_at": (datetime.now(timezone.utc) - timedelta(days=random.randint(1, 90))).isoformat(),
                "access_level": "internal",
            }
            documents.append(doc)

        return documents

    def _generate_sample_feedback(self, count: int) -> List[Dict]:
        """Generate realistic customer feedback."""
        import random
        random.seed(99)

        brands_categories = {
            "glowcraft": "skincare", "beautybloom": "skincare", "skinlabs": "skincare",
            "nourishwell": "food_beverage", "freshbasket": "food_beverage",
            "fitfuel": "food_beverage", "dailyfuel": "food_beverage",
            "vistara": "fashion", "stylehub": "fashion",
            "zenmind": "wellness", "purewell": "wellness",
        }

        feedback_templates = [
            # Positive
            "Absolutely love the {product} from {brand}! Results are visible after just 2 weeks.",
            "{brand} has completely transformed my routine. Best purchase this year!",
            "The quality of {brand} products is unmatched. Worth every rupee.",
            "Just received my {brand} order — packaging was beautiful and the product is amazing!",
            "Been using {brand} for 6 months now. Can't imagine switching to anything else.",
            "The customer service from {brand} was exceptional. Issue resolved within hours!",
            "Loving the new {product} from {brand}. The texture and results are incredible.",
            "{brand} delivery was super fast. Got it in 2 days! Highly impressed.",
            # Negative
            "The {product} from {brand} arrived damaged. Very disappointed with packaging.",
            "Ordered from {brand} 3 weeks ago, still no delivery update. Where is my order?",
            "The {product} caused an allergic reaction. Had to stop using it immediately.",
            "{brand} product quality has gone down significantly. Not what it used to be.",
            "The taste of {brand} product is completely off. Tastes stale and artificial.",
            "Customer service from {brand} is terrible. No response to my complaints for 5 days.",
            "The sizing chart on {brand} website is wrong. Ordered the wrong size.",
            "Overpriced for what you get. Found better quality at half the price elsewhere.",
            # Mixed/Suggestion
            "Love the {product} but wish the packaging was more eco-friendly.",
            "Great product from {brand} but delivery was delayed by a week.",
            "Would love to see more variety in {brand}'s product range.",
            "The {product} is good but the price point is too high for regular use.",
            "Suggestion: {brand} should add more SPF options for different skin types.",
        ]

        channels = ["amazon_review", "flipkart_review", "instagram_comment",
                    "google_review", "support_ticket", "app_store_review"]
        products_by_cat = {
            "skincare": ["serum", "moisturizer", "sunscreen", "face wash", "toner"],
            "food_beverage": ["granola", "protein bar", "honey", "ghee", "peanut butter"],
            "fashion": ["kurta", "dress", "top", "bag", "jeans"],
            "wellness": ["supplement", "ashwagandha", "tea", "protein powder"],
        }

        feedback = []
        for i in range(count):
            brand = random.choice(list(brands_categories.keys()))
            category = brands_categories[brand]
            products = products_by_cat.get(category, ["product"])
            template = random.choice(feedback_templates)

            feedback.append({
                "id": f"fb_{i}_{int(time.time()*1000)}",
                "brand": brand,
                "channel": random.choice(channels),
                "customer_id": f"cust_{random.randint(1000, 9999)}",
                "text": template.format(brand=brand, product=random.choice(products)),
                "region": random.choice(["Mumbai", "Delhi", "Bangalore", "Hyderabad",
                                         "Chennai", "Kolkata", "Pune", "Jaipur"]),
                "helpful_votes": random.randint(0, 50),
            })

        return feedback


def main():
    """Run the complete Think9 Cortex demonstration."""
    cortex = Think9Cortex()
    cortex.initialize()
    cortex.start()

    # Give agents time to start up
    time.sleep(1)

    # Run full pipeline demo
    results = cortex.run_full_pipeline_demo()

    # Print summary
    print("\n" + "=" * 60)
    print("THINK9 CORTEX — EXECUTION SUMMARY")
    print("=" * 60)

    for section, data in results.items():
        if section == "system_metrics":
            print(f"\n{section}:")
            for k, v in data.items():
                print(f"  {k}: {v}")
        else:
            print(f"\n{section}:")
            if isinstance(data, dict):
                for k, v in data.items():
                    if isinstance(v, (list, dict)):
                        print(f"  {k}: {str(v)[:200]}")
                    else:
                        print(f"  {k}: {v}")

    # Save results
    output_path = "think9_cortex_demo_results.json"
    # Convert numpy types for JSON serialization
    serializable = {}
    for key, value in results.items():
        if isinstance(value, dict):
            serializable[key] = {k: float(v) if isinstance(v, (np.floating, np.integer)) else v
                                  for k, v in value.items()}
        else:
            serializable[key] = value

    with open(output_path, "w") as f:
        json.dump(serializable, f, indent=2, default=str)
    print(f"\nResults saved to: {output_path}")

    cortex.stop()
    return results


if __name__ == "__main__":
    main()
