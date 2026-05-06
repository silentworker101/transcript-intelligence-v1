"""Classify each meeting as ``internal``, ``support``, or ``external``.

The dataset has very clean signals:
- All-internal email domains   -> internal
- ``Support Case #...`` titles -> support
- ``Aegis / <Customer> - ...`` -> external
- ``URGENT`` / ``ESCALATION``  -> usually support (incident on a customer)

Anything ambiguous falls through to an LLM tiebreaker.
"""

from __future__ import annotations

import re
from typing import Literal

import pandas as pd
from pydantic import BaseModel, Field

from .llm import chat_json, llm_enabled

CallType = Literal["internal", "support", "external"]

SUPPORT_TITLE_RE = re.compile(
    r"(support case|case #|ticket #|issue ticket)", re.IGNORECASE
)
INCIDENT_RE = re.compile(r"^(urgent|escalation|incident)\s*[:\-]", re.IGNORECASE)
INTERNAL_HINT_RE = re.compile(
    r"(weekly engineering standup|sprint (?:planning|retro)|all hands|"
    r"team sync|product sync|roadmap|war room|root cause analysis|"
    r"post[- ]incident review|launch readiness|design review|"
    r"competitive (?:landscape|response|threat)|win/loss|"
    r"adoption metrics|reliability|deployment plan|"
    r"audit preparation - internal|launch day checklist|quarterly planning)",
    re.IGNORECASE,
)
EXTERNAL_HINT_RE = re.compile(
    r"(renewal|q[1-4] (?:planning|business review)|onboarding|kickoff|"
    r"contract|business review|account (?:review|recovery)|"
    r"product feedback|deployment|workshop|preview|demo|expansion|"
    r"compliance review|annual review|tuning|setup|"
    r"vendor comparison|competitive evaluation)",
    re.IGNORECASE,
)


class CallTypeJudgement(BaseModel):
    callType: CallType
    confidence: float = Field(ge=0.0, le=1.0)
    reason: str


def _rule_based(row: pd.Series) -> tuple[CallType | None, str]:
    """Returns (label, reason) or (None, reason) if undecided."""
    title = (row.get("title") or "").strip()
    internal_count = int(row.get("internalCount") or 0)
    external_count = int(row.get("externalCount") or 0)

    if external_count == 0 and internal_count >= 1:
        return "internal", "all attendees internal"

    if SUPPORT_TITLE_RE.search(title):
        return "support", "title matches support case pattern"

    if INCIDENT_RE.search(title) and external_count >= 1:
        return "support", "incident/urgent escalation with customer present"

    if external_count >= 1:
        if EXTERNAL_HINT_RE.search(title):
            return "external", "title matches external/account work pattern"
        if title.lower().startswith("aegis /"):
            return "external", "Aegis / <customer> account-call format"

    return None, "ambiguous"


def _llm_fallback(row: pd.Series) -> CallTypeJudgement:
    sys = (
        "You classify a single meeting into exactly one of: 'internal' (all "
        "employees), 'support' (a customer case/incident with a support rep), "
        "or 'external' (account/sales/CS conversation). Reply as JSON: "
        '{"callType": "internal|support|external", "confidence": float, '
        '"reason": "short string"}.'
    )
    user = (
        f"Title: {row.get('title')}\n"
        f"Attendees (emails): {row.get('allEmails')}\n"
        f"Internal count: {row.get('internalCount')}\n"
        f"External count: {row.get('externalCount')}\n"
        f"Summary excerpt: {(row.get('summary') or '')[:600]}\n"
    )
    fallback = CallTypeJudgement(
        callType="external", confidence=0.5, reason="rule-based undecided; defaulting"
    )
    return chat_json(sys, user, CallTypeJudgement, fallback=fallback)


def classify(meetings: pd.DataFrame) -> pd.DataFrame:
    """Add columns ``callType``, ``callTypeReason``, ``callTypeSource`` to a copy."""
    out = meetings.copy()
    labels: list[str] = []
    reasons: list[str] = []
    sources: list[str] = []
    for _, row in out.iterrows():
        label, reason = _rule_based(row)
        if label is not None:
            labels.append(label)
            reasons.append(reason)
            sources.append("rule")
        else:
            judgement = _llm_fallback(row)
            labels.append(judgement.callType)
            reasons.append(judgement.reason)
            sources.append("llm" if llm_enabled() else "fallback")
    out["callType"] = labels
    out["callTypeReason"] = reasons
    out["callTypeSource"] = sources
    return out


if __name__ == "__main__":
    from .loader import load_dataset

    ds = load_dataset("dataset")
    classified = classify(ds.meetings)
    print(classified["callType"].value_counts())
    print(classified[classified["callTypeSource"] != "rule"][["title", "callType", "callTypeReason"]])
