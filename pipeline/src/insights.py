"""Bonus insights:

1. ``churn_risk`` per external customer.
2. ``action_item_followup`` -- did the next call with the same customer
   reference / close the prior call's action items?
3. ``support_to_engineering_bridge`` -- topic spikes in support that did or
   did not surface in internal engineering meetings within a 7-day window.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import timedelta
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd
from pydantic import BaseModel

from .llm import chat_json, llm_enabled


# ---- 1. Churn risk ----------------------------------------------------------


def churn_risk(meetings: pd.DataFrame, key_moments: pd.DataFrame) -> list[dict]:
    """Score each external customer 0..100 (higher = more risk).

    Components:
    - 40% weight: count of ``keyMoments.type == 'churn_signal'`` across calls.
    - 25% weight: sentiment trend slope across the customer's last calls.
    - 20% weight: last-call sentiment score (0-5 inverted).
    - 15% weight: share of negative outcome calls (overallSentiment in
      negative buckets).
    """

    customers = meetings[meetings["customerName"].notna()].copy()
    customers = customers.sort_values("startTime")
    rows: list[dict] = []
    for customer, grp in customers.groupby("customerName"):
        if grp.empty:
            continue
        scores = grp["sentimentScore"].astype(float).tolist()
        last_score = scores[-1]

        if len(scores) >= 2:
            x = np.arange(len(scores), dtype=float)
            slope = float(np.polyfit(x, scores, 1)[0])
        else:
            slope = 0.0

        meeting_ids = set(grp["meetingId"])
        cust_kms = key_moments[key_moments["meetingId"].isin(meeting_ids)]
        churn_signals = int((cust_kms["type"] == "churn_signal").sum())
        concerns = int((cust_kms["type"] == "concern").sum())

        neg_share = float(
            grp["overallSentiment"].astype(str).str.contains("negative", case=False).mean()
        )

        # 0..1 components, then weighted sum * 100
        c_signals = min(1.0, churn_signals / 5.0) * 0.4
        c_slope = max(0.0, -slope / 1.0) * 0.25  # negative slope -> risk
        c_last = (1.0 - last_score / 5.0) * 0.20
        c_neg = neg_share * 0.15
        score = round(100 * (c_signals + c_slope + c_last + c_neg), 1)

        # Reasoning
        drivers: list[str] = []
        if churn_signals:
            drivers.append(f"{churn_signals} churn-signal moments tagged in transcripts")
        if slope < -0.3:
            drivers.append(f"sentiment trend slope {slope:+.2f} across {len(scores)} calls")
        if last_score < 2.5:
            drivers.append(f"last call ended at {last_score:.1f}/5")
        if neg_share > 0.5:
            drivers.append(f"{neg_share*100:.0f}% of calls land in negative buckets")
        if concerns:
            drivers.append(f"{concerns} explicit concern moments")
        if not drivers:
            drivers.append("baseline risk: insufficient negative signals")

        rows.append(
            {
                "customerName": customer,
                "customerDomain": grp["customerDomain"].iloc[0],
                "callCount": int(len(grp)),
                "meanScore": float(np.mean(scores)),
                "lastScore": last_score,
                "trendSlope": slope,
                "churnSignals": churn_signals,
                "concernSignals": concerns,
                "negShare": neg_share,
                "riskScore": score,
                "tier": (
                    "critical" if score >= 60
                    else "elevated" if score >= 35
                    else "watch" if score >= 18
                    else "healthy"
                ),
                "drivers": drivers,
                "meetingIds": grp["meetingId"].tolist(),
            }
        )
    rows.sort(key=lambda r: r["riskScore"], reverse=True)
    return rows


# ---- 2. Action-item follow-up ----------------------------------------------


class FollowupJudgement(BaseModel):
    status: str  # "closed" | "partial" | "no_evidence" | "stalled"
    evidence: str = ""


def _heuristic_followup(action_text: str, later_text: str) -> FollowupJudgement:
    """Cheap deterministic fallback for follow-up detection."""
    a = action_text.lower()
    later = later_text.lower()
    # Extract significant 3+ char tokens
    tokens = [w for w in re.findall(r"[a-z][a-z0-9\-]{2,}", a)
              if w not in {"the", "and", "for", "with", "that", "from", "into",
                           "will", "send", "share", "draft", "set", "schedule",
                           "submit", "deliver", "prepare"}]
    if not tokens:
        return FollowupJudgement(status="no_evidence")
    hits = sum(1 for t in tokens if t in later)
    closed_kw = ("done", "completed", "delivered", "sent", "submitted",
                 "rolled out", "shipped", "closed", "fixed", "resolved")
    closed_evidence = next((kw for kw in closed_kw if kw in later), None)

    ratio = hits / len(tokens)
    if ratio > 0.4 and closed_evidence:
        return FollowupJudgement(
            status="closed",
            evidence=f"matched {hits}/{len(tokens)} tokens; mention of '{closed_evidence}'",
        )
    if ratio > 0.25:
        return FollowupJudgement(
            status="partial",
            evidence=f"matched {hits}/{len(tokens)} tokens but no closure verb",
        )
    return FollowupJudgement(status="no_evidence")


def action_item_followup(
    meetings: pd.DataFrame,
    action_items: pd.DataFrame,
    summaries: pd.DataFrame,
) -> list[dict]:
    """For each action item, look at later meetings (same customer or same
    internal team) within 30 days and judge whether the action was carried
    forward.
    """
    rows: list[dict] = []
    customer_calls: dict[str, list[dict]] = defaultdict(list)
    internal_calls: list[dict] = []
    for _, m in meetings.iterrows():
        record = {
            "meetingId": m["meetingId"],
            "title": m["title"],
            "startTime": m["startTime"],
            "summary": m["summary"] or "",
            "topicsRaw": m["topicsRaw"] or [],
        }
        if m.get("customerName"):
            customer_calls[m["customerName"]].append(record)
        else:
            internal_calls.append(record)

    for arr in customer_calls.values():
        arr.sort(key=lambda r: r["startTime"])
    internal_calls.sort(key=lambda r: r["startTime"])

    meetings_indexed = meetings.set_index("meetingId")
    for _, ai in action_items.iterrows():
        mid = ai["meetingId"]
        if mid not in meetings_indexed.index:
            continue
        m = meetings_indexed.loc[mid]
        when = m["startTime"]
        text = ai["text"] or ai["raw"]
        owner = ai["owner"]
        customer = m.get("customerName")
        if customer:
            laters = [
                c for c in customer_calls.get(customer, [])
                if c["startTime"] > when
                and c["startTime"] - when <= timedelta(days=45)
            ]
        else:
            laters = [
                c for c in internal_calls
                if c["startTime"] > when
                and c["startTime"] - when <= timedelta(days=14)
            ]

        if not laters:
            rows.append(
                {
                    "meetingId": mid,
                    "title": m["title"],
                    "owner": owner,
                    "text": text,
                    "status": "no_followup_call",
                    "evidence": "",
                    "followupMeetingId": None,
                    "followupTitle": None,
                    "daysToFollowup": None,
                }
            )
            continue

        nxt = laters[0]
        joined_text = (nxt["summary"] or "") + " | " + ", ".join(nxt["topicsRaw"])
        if llm_enabled():
            sys = (
                "Did the action item below appear closed, partially addressed, "
                "or unmentioned in the follow-up call summary? Respond JSON: "
                '{"status": "closed|partial|no_evidence|stalled", "evidence": "..."}.'
            )
            user = (
                f"Action item ({owner}): {text}\n\n"
                f"Follow-up call title: {nxt['title']}\n"
                f"Follow-up summary: {joined_text}\n"
            )
            judgement = chat_json(
                sys, user, FollowupJudgement,
                fallback=_heuristic_followup(text, joined_text),
            )
        else:
            judgement = _heuristic_followup(text, joined_text)

        rows.append(
            {
                "meetingId": mid,
                "title": m["title"],
                "owner": owner,
                "text": text,
                "status": judgement.status,
                "evidence": judgement.evidence,
                "followupMeetingId": nxt["meetingId"],
                "followupTitle": nxt["title"],
                "daysToFollowup": int((nxt["startTime"] - when).days),
            }
        )
    return rows


# ---- 3. Support -> Engineering bridge --------------------------------------


def support_to_eng_bridge(meetings: pd.DataFrame) -> list[dict]:
    """Detect support topic spikes and whether they showed up in internal
    engineering meetings within a 7-day window.
    """
    df = meetings.copy().sort_values("startTime")

    # Per (week, primaryTopic) count of support calls
    df["week"] = df["startTime"].dt.tz_convert("UTC").dt.tz_localize(None).dt.to_period("W")
    support = df[df["callType"] == "support"]
    spikes_by_week_topic: dict[tuple, list[str]] = defaultdict(list)
    for (wk, topic), grp in support.groupby(["week", "primaryTopic"]):
        if len(grp) >= 2:
            spikes_by_week_topic[(wk, topic)] = grp["meetingId"].tolist()

    rows: list[dict] = []
    for (wk, topic), support_mids in spikes_by_week_topic.items():
        wk_start = wk.start_time
        wk_end = wk_start + timedelta(days=7)
        window_start = wk_start - timedelta(days=2)
        internal_window = df[
            (df["callType"] == "internal")
            & (df["startTime"].dt.tz_localize(None) >= window_start)
            & (df["startTime"].dt.tz_localize(None) <= wk_end)
        ]
        topic_match = internal_window[internal_window["primaryTopic"] == topic]
        rows.append(
            {
                "weekStart": wk_start.date().isoformat(),
                "topic": topic,
                "supportCallCount": len(support_mids),
                "supportMeetingIds": support_mids,
                "internalCallsOnSameTopic": int(len(topic_match)),
                "internalMeetingIds": topic_match["meetingId"].tolist(),
                "covered": bool(len(topic_match) > 0),
                "exampleSupportTitle": meetings[
                    meetings["meetingId"] == support_mids[0]
                ]["title"].iloc[0],
            }
        )
    rows.sort(key=lambda r: (not r["covered"], -r["supportCallCount"]))
    return rows


# ---- entry point ------------------------------------------------------------


def write_outputs(
    out_dir: Path,
    meetings: pd.DataFrame,
    action_items: pd.DataFrame,
    summaries: pd.DataFrame,
    key_moments: pd.DataFrame,
) -> dict:
    from . import jsonsafe

    out_dir.mkdir(parents=True, exist_ok=True)
    churn = churn_risk(meetings, key_moments)
    followup = action_item_followup(meetings, action_items, summaries)
    bridge = support_to_eng_bridge(meetings)
    jsonsafe.write(out_dir / "churn_risk.json", churn)
    jsonsafe.write(out_dir / "action_followup.json", followup)
    jsonsafe.write(out_dir / "support_eng_bridge.json", bridge)

    # Summary card numbers for the dashboard
    open_actions = sum(1 for r in followup if r["status"] in {"no_evidence", "no_followup_call", "stalled"})
    closed_actions = sum(1 for r in followup if r["status"] == "closed")
    partial_actions = sum(1 for r in followup if r["status"] == "partial")
    coverage = sum(1 for b in bridge if b["covered"])

    summary = {
        "customersAtRisk": sum(1 for c in churn if c["tier"] in {"elevated", "critical"}),
        "criticalCustomers": [c["customerName"] for c in churn if c["tier"] == "critical"],
        "totalActionItems": int(len(action_items)),
        "actionItemsClosed": closed_actions,
        "actionItemsPartial": partial_actions,
        "actionItemsOpen": open_actions,
        "supportSpikesTotal": len(bridge),
        "supportSpikesCovered": coverage,
        "supportSpikesUncovered": len(bridge) - coverage,
    }
    jsonsafe.write(out_dir / "insights_summary.json", summary)
    return summary


if __name__ == "__main__":
    from .call_type import classify
    from .loader import load_dataset
    from .topics import build_taxonomy, assign_topics

    ds = load_dataset("dataset")
    classified = classify(ds.meetings)
    taxonomy = build_taxonomy(classified)
    assigned = assign_topics(classified, taxonomy)
    s = write_outputs(
        Path("web/public/data"),
        assigned,
        ds.action_items,
        ds.summaries,
        ds.key_moments,
    )
    print(json.dumps(s, indent=2, default=str))
