"""Topic categorization (hybrid).

Pipeline:
1. Union all raw ``topics`` strings across the dataset.
2. Build a canonical taxonomy of 10-15 themes (LLM-collapsed; deterministic
   fallback below uses observed keyword evidence).
3. TF-IDF + KMeans cluster the meetings on ``title + summary + topicsRaw`` as
   a structural sanity check.
4. Multi-label assign each meeting to canonical themes (LLM-judged; fallback
   uses keyword/regex matching against the taxonomy keywords).
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field
from sklearn.cluster import KMeans
from sklearn.feature_extraction.text import TfidfVectorizer

from .llm import chat_json, llm_enabled


# ---- Taxonomy ---------------------------------------------------------------


# Curated from observed `topicsRaw` patterns across the 100 meetings.
# When LLM_USE is on, this acts as the "fallback" passed to the LLM-driven
# collapse step (we ask the LLM to refine/rename, but accept this baseline).
DEFAULT_TAXONOMY: list[dict] = [
    {
        "id": "outage_reliability",
        "label": "Outage & Reliability",
        "description": "Active outages, post-incident reviews, root cause analysis, "
                       "infrastructure reliability of the Detect / Comply / Identity products.",
        "keywords": [
            "outage", "incident", "war room", "downtime", "pipeline failure",
            "root cause", "post-incident", "postmortem", "remediation", "reliability",
            "scalability", "reliability sprint", "redundancy", "kafka",
        ],
    },
    {
        "id": "compliance_audit",
        "label": "Compliance & Audit",
        "description": "SOC 2, ISO 27001, HIPAA, PCI DSS audit prep and reviews.",
        "keywords": [
            "soc 2", "soc2", "iso 27001", "iso27001", "hipaa", "pci", "audit",
            "compliance review", "compliance template",
        ],
    },
    {
        "id": "renewal_expansion",
        "label": "Renewal & Expansion",
        "description": "Renewal discussions, multi-year deals, module/seat expansion.",
        "keywords": [
            "renewal", "multi-year", "annual review", "expansion", "contract",
            "qbr", "business review",
        ],
    },
    {
        "id": "billing_pricing",
        "label": "Billing & Pricing",
        "description": "Invoice disputes, overage charges, seat counts, pricing.",
        "keywords": [
            "billing", "invoice", "overage", "seat overage", "pricing",
            "license upgrade", "billing adjustment",
        ],
    },
    {
        "id": "onboarding_adoption",
        "label": "Onboarding & Adoption",
        "description": "New customer kickoffs, deployment kickoffs, adoption tracking.",
        "keywords": [
            "onboarding", "kickoff", "deployment", "adoption", "ga deployment",
            "launch readiness", "early access", "preview",
        ],
    },
    {
        "id": "product_bug",
        "label": "Product Bug",
        "description": "Customer-reported defects: false positives, alerts not firing, "
                       "data gaps, integration timeouts.",
        "keywords": [
            "bug", "false positive", "alerts not firing", "data gaps",
            "timeout", "delay", "latency", "discrepancy", "failures",
            "rotation bug", "report formatting",
        ],
    },
    {
        "id": "feature_request",
        "label": "Feature Request",
        "description": "Customer-requested features, custom reports, custom templates.",
        "keywords": [
            "feature request", "custom report", "custom compliance template",
            "granular restore", "scim provisioning",
        ],
    },
    {
        "id": "roadmap_planning",
        "label": "Roadmap & Planning",
        "description": "Internal sprint planning, quarterly roadmap, design reviews, "
                       "team retros.",
        "keywords": [
            "sprint planning", "sprint retro", "roadmap", "quarterly planning",
            "q2 planning", "design review", "launch checklist", "retro",
        ],
    },
    {
        "id": "account_health",
        "label": "Account Health & Escalation",
        "description": "At-risk accounts, escalations, post-incident customer reviews.",
        "keywords": [
            "concerns", "escalation", "account recovery", "account review",
            "post-incident review", "service reliability discussion",
            "platform concerns",
        ],
    },
    {
        "id": "security_threat",
        "label": "Security & Threat Detection",
        "description": "Threat detection tuning, security monitoring, threat visibility.",
        "keywords": [
            "threat detection", "threat visibility", "security monitoring",
            "detect tuning", "threat tuning",
        ],
    },
    {
        "id": "integration_connectivity",
        "label": "Integrations & Connectivity",
        "description": "SAML/SCIM/LDAP/SSO/MFA configuration, third-party connectors, "
                       "API integration issues.",
        "keywords": [
            "saml", "scim", "ldap", "sso", "mfa", "siem connector",
            "api integration", "logvault", "s3 backup connector",
            "group policy sync",
        ],
    },
    {
        "id": "identity_access",
        "label": "Identity & Access Management",
        "description": "Identity module setup, identity team roadmap, identity "
                       "deployment.",
        "keywords": [
            "identity module", "identity team", "identity roadmap",
            "identity deployment", "identity management",
        ],
    },
    {
        "id": "internal_ops",
        "label": "Internal Operations",
        "description": "All-hands, weekly engineering standup, win/loss, internal "
                       "syncs that aren't planning or incident.",
        "keywords": [
            "all hands", "engineering standup", "win/loss", "product sync",
        ],
    },
    {
        "id": "competitive",
        "label": "Competitive Intelligence",
        "description": "Competitive landscape, vendor comparisons, customer "
                       "evaluations against alternatives.",
        "keywords": [
            "competitive", "vendor comparison", "competitor",
            "competitive evaluation", "competitive landscape",
            "competitive response", "competitive threat",
        ],
    },
    {
        "id": "product_feedback",
        "label": "Product Feedback",
        "description": "Customer feedback sessions and roadmap reviews on a "
                       "specific product (Detect, Comply, Identity, Protect).",
        "keywords": [
            "product feedback", "feedback session", "roadmap review",
            "backup strategy",
        ],
    },
]


class CanonicalTopic(BaseModel):
    id: str
    label: str
    description: str
    keywords: list[str] = Field(default_factory=list)


class Taxonomy(BaseModel):
    topics: list[CanonicalTopic]


class TopicAssignment(BaseModel):
    primary: str
    secondary: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0, default=0.6)


# ---- Taxonomy build ---------------------------------------------------------


def collect_raw_topics(meetings: pd.DataFrame) -> list[tuple[str, int]]:
    counter: Counter[str] = Counter()
    for topics in meetings["topicsRaw"]:
        for t in topics or []:
            counter[t.strip().lower()] += 1
    return counter.most_common()


def build_taxonomy(meetings: pd.DataFrame) -> Taxonomy:
    """Either ask an LLM to collapse the observed topics, or use the curated default."""
    raw = collect_raw_topics(meetings)
    if not llm_enabled():
        return Taxonomy(topics=[CanonicalTopic(**t) for t in DEFAULT_TAXONOMY])

    sys = (
        "You are categorizing call-transcript topics for a B2B security SaaS. "
        "Given a frequency-ranked list of raw topic phrases, collapse them into "
        "10-15 canonical themes that are mutually distinct and decision-useful "
        "for support, sales/CS, product, and engineering leaders. "
        "For each theme return: id (snake_case), label (Title Case), description "
        "(1 sentence), keywords (5-15 short phrases that strongly indicate this "
        "theme). Reply as JSON: "
        '{"topics": [{"id": "...", "label": "...", "description": "...", '
        '"keywords": ["..."]}]}.'
    )
    user = "Raw topics with counts (most common first):\n" + "\n".join(
        f"- {phrase} ({count})" for phrase, count in raw[:200]
    )
    fallback = Taxonomy(topics=[CanonicalTopic(**t) for t in DEFAULT_TAXONOMY])
    return chat_json(sys, user, Taxonomy, fallback=fallback)


# ---- Clustering sanity check ------------------------------------------------


def cluster_meetings(meetings: pd.DataFrame, n_clusters: int = 14) -> pd.Series:
    docs = (
        meetings["title"].fillna("").astype(str)
        + ". "
        + meetings["topicsRaw"].apply(lambda xs: ", ".join(xs or []))
        + ". "
        + meetings["summary"].fillna("").astype(str)
    )
    vec = TfidfVectorizer(
        max_features=4000, stop_words="english", ngram_range=(1, 2), min_df=2
    )
    X = vec.fit_transform(docs)
    km = KMeans(n_clusters=n_clusters, n_init=10, random_state=42)
    labels = km.fit_predict(X)
    return pd.Series(labels, index=meetings.index, name="clusterId")


# ---- Multi-label assignment -------------------------------------------------


def _keyword_assign(row: pd.Series, taxonomy: Taxonomy) -> TopicAssignment:
    haystack = " ".join(
        [
            (row.get("title") or ""),
            ", ".join(row.get("topicsRaw") or []),
            (row.get("summary") or "")[:1500],
        ]
    ).lower()
    scores: list[tuple[str, int]] = []
    for topic in taxonomy.topics:
        score = 0
        for kw in topic.keywords:
            kw_l = kw.lower()
            score += len(re.findall(rf"\b{re.escape(kw_l)}\b", haystack))
        if score > 0:
            scores.append((topic.id, score))
    if not scores:
        return TopicAssignment(primary="internal_ops", secondary=[], confidence=0.3)
    scores.sort(key=lambda x: x[1], reverse=True)
    primary, top = scores[0]
    secondary = [tid for tid, sc in scores[1:4] if sc >= max(1, top // 2)]
    confidence = min(0.95, 0.5 + 0.1 * top)
    return TopicAssignment(primary=primary, secondary=secondary, confidence=confidence)


def _llm_assign(row: pd.Series, taxonomy: Taxonomy, cluster_id: int) -> TopicAssignment:
    sys = (
        "You assign one meeting to a primary canonical topic and 0-3 secondary "
        "topics from a fixed taxonomy. Reply as JSON: "
        '{"primary": "topic_id", "secondary": ["topic_id"], "confidence": float}.'
    )
    tax_lines = "\n".join(f"- {t.id}: {t.label} -- {t.description}" for t in taxonomy.topics)
    user = (
        f"Taxonomy:\n{tax_lines}\n\n"
        f"Meeting title: {row.get('title')}\n"
        f"Existing raw topics: {row.get('topicsRaw')}\n"
        f"Cluster id (hint, not authoritative): {cluster_id}\n"
        f"Summary: {(row.get('summary') or '')[:1200]}\n"
    )
    fallback = _keyword_assign(row, taxonomy)
    return chat_json(sys, user, TopicAssignment, fallback=fallback)


def assign_topics(meetings: pd.DataFrame, taxonomy: Taxonomy) -> pd.DataFrame:
    out = meetings.copy()
    cluster = cluster_meetings(out)
    out["clusterId"] = cluster

    primaries: list[str] = []
    secondaries: list[list[str]] = []
    confidences: list[float] = []
    sources: list[str] = []
    for _, row in out.iterrows():
        if llm_enabled():
            res = _llm_assign(row, taxonomy, int(row["clusterId"]))
            sources.append("llm")
        else:
            res = _keyword_assign(row, taxonomy)
            sources.append("keyword")
        primaries.append(res.primary)
        secondaries.append(res.secondary)
        confidences.append(res.confidence)

    out["primaryTopic"] = primaries
    out["secondaryTopics"] = secondaries
    out["topicConfidence"] = confidences
    out["topicSource"] = sources
    return out


# ---- Persistence ------------------------------------------------------------


def write_outputs(out_dir: Path, taxonomy: Taxonomy, assignments: pd.DataFrame) -> None:
    from . import jsonsafe

    out_dir.mkdir(parents=True, exist_ok=True)
    jsonsafe.write(
        out_dir / "categories.json",
        [t.model_dump() for t in taxonomy.topics],
    )
    examples_by_topic: dict[str, list[dict]] = {}
    for _, row in assignments.iterrows():
        examples_by_topic.setdefault(row["primaryTopic"], []).append(
            {
                "meetingId": row["meetingId"],
                "title": row["title"],
                "callType": row.get("callType"),
                "summary": (row.get("summary") or "")[:280],
                "confidence": float(row["topicConfidence"]),
            }
        )
    for topic_id, items in examples_by_topic.items():
        items.sort(key=lambda x: x["confidence"], reverse=True)
        examples_by_topic[topic_id] = items[:5]

    enriched = []
    for _, row in assignments.iterrows():
        enriched.append(
            {
                "meetingId": row["meetingId"],
                "primaryTopic": row["primaryTopic"],
                "secondaryTopics": row["secondaryTopics"],
                "confidence": float(row["topicConfidence"]),
                "clusterId": int(row["clusterId"]),
                "source": row["topicSource"],
            }
        )
    jsonsafe.write(out_dir / "topic_assignments.json", enriched)
    jsonsafe.write(out_dir / "topic_examples.json", examples_by_topic)


if __name__ == "__main__":
    from .call_type import classify
    from .loader import load_dataset

    ds = load_dataset("dataset")
    classified = classify(ds.meetings)
    taxonomy = build_taxonomy(classified)
    assigned = assign_topics(classified, taxonomy)
    print(assigned["primaryTopic"].value_counts())
    out_dir = Path("web/public/data")
    write_outputs(out_dir, taxonomy, assigned)
    print(f"wrote outputs to {out_dir}")
