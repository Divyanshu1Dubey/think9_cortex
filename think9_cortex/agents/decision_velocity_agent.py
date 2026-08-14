"""
Think9 Cortex — Agent 3: Decision Velocity & Institutional Memory Agent
The "Think9 Brain" — centralizes organizational knowledge, meeting notes,
legal playbooks, and brand histories to accelerate operational decisions.

Architecture:
  Knowledge Ingestion → Embedding + Indexing → Vector Retrieval → Context Assembly → Decision Support
"""

import re
import math
import json
import hashlib
from typing import Dict, List, Optional, Tuple, Any
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass, field
from collections import defaultdict
from enum import Enum

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from agents.base_agent import BaseAgent, AgentCapability, AgentStatus
from agents.telemetry import traced
from core.event_bus import (
    Event, EventType, EventPriority, global_event_bus
)


class KnowledgeType(Enum):
    MEETING_NOTES = "meeting_notes"
    LEGAL_PLAYBOOK = "legal_playbook"
    BRAND_HISTORY = "brand_history"
    OPERATIONAL_SOP = "operational_sop"
    DECISION_RECORD = "decision_record"
    MARKET_RESEARCH = "market_research"
    VENDOR_CONTRACT = "vendor_contract"
    PRODUCT_SPEC = "product_spec"
    FINANCIAL_REPORT = "financial_report"
    COMPETITOR_INTEL = "competitor_intel"


@dataclass
class KnowledgeDocument:
    """Structured document in the institutional knowledge base."""
    doc_id: str
    title: str
    knowledge_type: str
    brand: Optional[str]
    content: str
    summary: str
    tags: List[str]
    author: str
    created_at: str
    updated_at: str
    access_level: str = "internal"  # "internal", "restricted", "public"
    embedding: Optional[np.ndarray] = None
    relevance_score: float = 0.0


@dataclass
class DecisionContext:
    """Retrieved context for a decision query."""
    query: str
    relevant_docs: List[Tuple[KnowledgeDocument, float]]
    similar_past_decisions: List[Dict]
    recommended_action: str
    confidence: float
    caveats: List[str]


class DecisionVelocityAgent(BaseAgent):
    """
    Think9 Brain — the central institutional memory agent.
    Implements RAG (Retrieval-Augmented Generation) pattern with:
    - TF-IDF + cosine similarity for document retrieval
    - Knowledge graph for entity relationships
    - Decision pattern matching from past decisions
    - Automatic knowledge extraction from meeting transcripts

    Key capabilities:
    - Multi-modal knowledge ingestion (text, structured, semi-structured)
    - Semantic search with Indian English context
    - Decision pattern recognition
    - Legal compliance flagging
    - Brand-specific context retrieval
    """

    def __init__(self):
        super().__init__(
            name="DecisionVelocity",
            capabilities=[
                AgentCapability.DOCUMENT_INGESTION,
                AgentCapability.VECTOR_SEARCH,
                AgentCapability.EMBEDDING_GENERATION,
                AgentCapability.REPORT_SYNTHESIS,
                AgentCapability.TEXT_ANALYSIS,
            ],
            description="Centralized institutional memory and decision intelligence",
        )

        self._knowledge_base: Dict[str, KnowledgeDocument] = {}
        self._decision_history: List[Dict] = []
        self._entity_relations: Dict[str, List[str]] = defaultdict(list)

        # TF-IDF for retrieval
        self._vectorizer = TfidfVectorizer(
            max_features=5000,
            ngram_range=(1, 2),
            stop_words="english",
            min_df=1,
            max_df=1.0,
        )
        self._doc_vectors = None
        self._doc_ids: List[str] = []

        self._config = {
            "top_k_retrieval": 5,
            "similarity_threshold": 0.15,
            "decision_similarity_threshold": 0.5,
            "knowledge_decay_days": 365,
        }

    def _register_handlers(self):
        global_event_bus.subscribe("knowledge_ingested", self._on_knowledge)

    def _on_knowledge(self, event: Event):
        self.enqueue(event)

    def process_event(self, event: Event):
        if event.event_type == "knowledge_ingested":
            self._ingest_document(event.payload)

    def _ingest_document(self, payload: Dict) -> KnowledgeDocument:
        """Ingest and index a new document."""
        content = payload.get("content", "")
        doc = KnowledgeDocument(
            doc_id=payload.get("id", f"doc_{hashlib.md5(content.encode()).hexdigest()[:8]}"),
            title=payload.get("title", "Untitled"),
            knowledge_type=payload.get("knowledge_type", "general"),
            brand=payload.get("brand"),
            content=content,
            summary=self._generate_summary(content),
            tags=self._extract_tags(content, payload.get("title", "")),
            author=payload.get("author", "system"),
            created_at=payload.get("created_at", datetime.now(timezone.utc).isoformat()),
            updated_at=datetime.now(timezone.utc).isoformat(),
            access_level=payload.get("access_level", "internal"),
        )

        # Extract entities for knowledge graph
        self._extract_entities(doc)

        self._knowledge_base[doc.doc_id] = doc
        self._rebuild_index()

        # Notify other agents
        self.emit("knowledge_indexed", {
            "doc_id": doc.doc_id,
            "type": doc.knowledge_type,
            "brand": doc.brand,
            "tags": doc.tags,
        }, EventPriority.NORMAL)

        return doc

    def _generate_summary(self, content: str, max_sentences: int = 3) -> str:
        """Extractive summarization using sentence scoring."""
        sentences = re.split(r'(?<=[.!?])\s+', content)
        if len(sentences) <= max_sentences:
            return content[:500]

        # Score sentences by position, length, keyword density
        word_freq: Dict[str, int] = defaultdict(int)
        for word in content.lower().split():
            if len(word) > 3:
                word_freq[word] += 1

        scored = []
        for i, sent in enumerate(sentences):
            words = sent.lower().split()
            keyword_score = sum(word_freq.get(w, 0) for w in words) / max(len(words), 1)
            position_score = 1.0 if i < 3 else (0.5 if i < len(sentences) * 0.7 else 0.2)
            length_score = min(1.0, len(words) / 20)
            total_score = keyword_score * 0.5 + position_score * 0.3 + length_score * 0.2
            scored.append((total_score, i, sent))

        scored.sort(reverse=True)
        top_sentences = sorted(scored[:max_sentences], key=lambda x: x[1])
        return " ".join(s for _, _, s in top_sentences)[:500]

    def _extract_tags(self, content: str, title: str) -> List[str]:
        """Extract meaningful tags using keyword extraction."""
        domain_tags = [
            "pricing", "marketing", "product", "legal", "compliance",
            "vendor", "launch", "strategy", "operations", "finance",
            "branding", "packaging", "formulation", "regulatory", "team",
            "Q1", "Q2", "Q3", "Q4", "growth", "expansion", "cost",
        ]

        text = (title + " " + content).lower()
        found = [tag for tag in domain_tags if tag.lower() in text]

        # Extract proper nouns (brand-like terms)
        proper_nouns = re.findall(r'\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b', title + " " + content[:500])
        found.extend([p.lower() for p in proper_nouns if len(p) > 3][:5])

        return list(set(found))

    def _extract_entities(self, doc: KnowledgeDocument):
        """Build knowledge graph by extracting entities and relationships."""
        brands = ["glowcraft", "nourishwell", "fitfuel", "vistara", "purebharat",
                  "zenmind", "freshbasket", "stylehub", "mindfulmeals", "pureghee"]
        found_brands = [b for b in brands if b.lower() in doc.content.lower()]
        for brand in found_brands:
            self._entity_relations[brand].append(doc.doc_id)

        # Extract people mentions
        people = re.findall(r'\b(?:CEO|CTO|CFO|Director|VP|Head|Manager|Founder)\s+([A-Z][a-z]+)\b',
                            doc.content)
        for person in people:
            self._entity_relations[person.lower()].append(doc.doc_id)

    def _rebuild_index(self):
        """Rebuild TF-IDF index when documents change."""
        if not self._knowledge_base:
            return
        documents = [d.content for d in self._knowledge_base.values()]
        self._doc_vectors = self._vectorizer.fit_transform(documents)
        self._doc_ids = list(self._knowledge_base.keys())

    @traced("semantic_search")
    def query(self, query_text: str, brand: Optional[str] = None,
              knowledge_type: Optional[str] = None, top_k: int = 5) -> DecisionContext:
        """
        Semantic search over the knowledge base with optional filters.
        Uses TF-IDF cosine similarity for retrieval + context assembly.
        """
        if not self._knowledge_base or self._doc_vectors is None:
            return DecisionContext(
                query=query_text,
                relevant_docs=[],
                similar_past_decisions=[],
                recommended_action="Insufficient knowledge base. Please ingest more documents.",
                confidence=0.0,
                caveats=["Knowledge base is empty or not indexed."],
            )

        # Vectorize query
        query_vec = self._vectorizer.transform([query_text])

        # Compute similarity
        similarities = cosine_similarity(query_vec, self._doc_vectors)[0]

        # Apply filters
        scored_docs = []
        for idx, score in enumerate(similarities):
            if score < self._config["similarity_threshold"]:
                continue
            doc_id = self._doc_ids[idx]
            doc = self._knowledge_base[doc_id]

            # Brand filter
            if brand and doc.brand and doc.brand.lower() != brand.lower():
                continue

            # Knowledge type filter
            if knowledge_type and doc.knowledge_type != knowledge_type:
                continue

            scored_docs.append((doc, float(score)))

        scored_docs.sort(key=lambda x: x[1], reverse=True)
        top_docs = scored_docs[:top_k]

        # Find similar past decisions
        similar_decisions = self._find_similar_decisions(query_text)

        # Generate recommendation
        recommendation, confidence, caveats = self._synthesize_recommendation(
            query_text, top_docs, similar_decisions
        )

        return DecisionContext(
            query=query_text,
            relevant_docs=top_docs,
            similar_past_decisions=similar_decisions,
            recommended_action=recommendation,
            confidence=confidence,
            caveats=caveats,
        )

    def _find_similar_decisions(self, query: str, threshold: float = None) -> List[Dict]:
        """Find past decisions similar to the current query."""
        threshold = threshold or self._config["decision_similarity_threshold"]
        if not self._decision_history:
            return []

        query_vec = self._vectorizer.transform([query])

        similar = []
        for decision in self._decision_history:
            if "context" not in decision:
                continue
            context_vec = self._vectorizer.transform([decision["context"]])
            sim = cosine_similarity(query_vec, context_vec)[0][0]
            if sim > threshold:
                similar.append({**decision, "similarity": float(sim)})

        return sorted(similar, key=lambda x: x["similarity"], reverse=True)[:3]

    def _synthesize_recommendation(self, query: str, docs: List[Tuple],
                                   decisions: List[Dict]) -> Tuple[str, float, List[str]]:
        """Synthesize a recommendation from retrieved documents and past decisions."""
        if not docs:
            return (
                "No relevant knowledge found. Consider ingesting documents related to this query.",
                0.0,
                ["Knowledge base may be incomplete for this domain."],
            )

        # Combine evidence
        evidence_text = " ".join(d.content[:200] for d, _ in docs[:3])
        key_themes = set()
        for d, _ in docs:
            key_themes.update(d.tags[:3])

        confidence = min(0.95, docs[0][1] * 1.2)  # boost confidence from top doc

        if decisions:
            past_outcome = decisions[0].get("outcome", "unknown")
            recommendation = (
                f"Based on {len(docs)} relevant documents and {len(decisions)} similar past decisions, "
                f"key themes: {', '.join(list(key_themes)[:5])}. "
                f"Past similar decision resulted in: {past_outcome}. "
                f"Consider following the established pattern while adapting to current context."
            )
        else:
            recommendation = (
                f"Based on {len(docs)} relevant documents, "
                f"key themes: {', '.join(list(key_themes)[:5])}. "
                f"Proceed with documented best practices but validate for current context."
            )

        caveats = []
        if len(docs) < 3:
            caveats.append("Limited document coverage — verify against additional sources.")
        if any(d.knowledge_type == "legal_playbook" for d, _ in docs):
            caveats.append("Legal constraints identified — consult legal team before proceeding.")
        if any(d.knowledge_type == "brand_history" for d, _ in docs):
            caveats.append("Brand-specific context found — ensure alignment with brand positioning.")

        return recommendation, confidence, caveats

    def record_decision(self, context: str, decision: str, outcome: str,
                        brand: Optional[str] = None):
        """Record a decision for future pattern matching."""
        self._decision_history.append({
            "id": f"dec_{int(datetime.now(timezone.utc).timestamp())}",
            "context": context,
            "decision": decision,
            "outcome": outcome,
            "brand": brand,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

    def get_knowledge_stats(self) -> Dict:
        """Generate knowledge base statistics."""
        type_counts = defaultdict(int)
        brand_counts = defaultdict(int)
        for doc in self._knowledge_base.values():
            type_counts[doc.knowledge_type] += 1
            if doc.brand:
                brand_counts[doc.brand] += 1

        return {
            "total_documents": len(self._knowledge_base),
            "document_types": dict(type_counts),
            "brands_with_knowledge": len(brand_counts),
            "decisions_recorded": len(self._decision_history),
            "entity_relations": len(self._entity_relations),
            "index_size": len(self._doc_ids),
            "vocabulary_size": len(self._vectorizer.vocabulary_) if hasattr(self._vectorizer, 'vocabulary_') else 0,
        }
