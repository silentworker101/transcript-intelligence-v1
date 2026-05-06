"""Sentiment analysis & cross-call rollups.

We trust the source labels:
- ``meetings.sentimentScore`` is a 0..5 float per meeting.
- ``meetings.overallSentiment`` is a categorical bucket (e.g. ``mixed-positive``).
- ``sentences.sentimentType`` is one of {positive, neutral, negative}.

This module produces:
- ``sentiment_summary.json``      -- KPIs + by-call-type distribution
- ``sentiment_trajectory.json``   -- first vs last quartile per meeting
- ``customer_sentiment.json``     -- per-customer rollup with trend slope
- ``sentiment_by_topic.json``     -- avg score per primary topic
- ``sentiment_timeseries.json``   -- weekly mean by call type
- ``speaker_divergence.json``     -- internal vs customer side per call
- ``narratives.json``             -- short written interpretations
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from statistics import mean

import numpy as np
import pandas as pd

INTERNAL_DOMAIN = "aegiscloud.com"

SENT_TO_VAL = {"positive": 1.0, "neutral": 0.0, "negative": -1.0}


def _avg_sent(series: pd.Series) -> float:
    vals = [SENT_TO_VAL.get(s, 0.0) for s in series.dropna()]
    return float(mean(vals)) if vals else 0.0


def _slope(values: list[float]) -> float:
    """Simple least-squares slope; 0.0 if <2 points."""
    if len(values) < 2:
        return 0.0
    x = np.arange(len(values), dtype=float)
    y = np.array(values, dtype=float)
    return float(np.polyfit(x, y, 1)[0])


def by_call_type(meetings: pd.DataFrame) -> dict:
    out: dict = {}
    for ct, grp in meetings.groupby("callType"):
        out[ct] = {
            "count": int(len(grp)),
            "meanScore": float(grp["sentimentScore"].mean()),
            "medianScore": float(grp["sentimentScore"].median()),
            "stdScore": float(grp["sentimentScore"].std() or 0.0),
            "negShare": float((grp["sentimentScore"] < 2.5).mean()),
            "posShare": float((grp["sentimentScore"] >= 3.5).mean()),
            "buckets": grp["overallSentiment"]
            .value_counts()
            .to_dict(),
        }
    return out


def trajectory(meetings: pd.DataFrame, sentences: pd.DataFrame) -> list[dict]:
    """For each meeting compute mean per-sentence sentiment in first vs last
    quartile of call time. Negative drift is the churn risk signal."""
    rows: list[dict] = []
    for mid, sgrp in sentences.groupby("meetingId"):
        sgrp = sgrp.sort_values("time").reset_index(drop=True)
        n = len(sgrp)
        if n < 8:
            continue
        q = n // 4
        first = _avg_sent(sgrp.iloc[:q]["sentimentType"])
        last = _avg_sent(sgrp.iloc[-q:]["sentimentType"])
        meeting = meetings[meetings["meetingId"] == mid].iloc[0]
        rows.append(
            {
                "meetingId": mid,
                "title": meeting["title"],
                "callType": meeting["callType"],
                "customerName": meeting.get("customerName"),
                "first": first,
                "last": last,
                "drift": last - first,
                "sentimentScore": float(meeting["sentimentScore"]),
            }
        )
    rows.sort(key=lambda r: r["drift"])
    return rows


def customer_sentiment(meetings: pd.DataFrame) -> list[dict]:
    """Per-customer aggregation with simple trend slope across their calls."""
    out: list[dict] = []
    customer_meetings = meetings[meetings["customerName"].notna()].copy()
    customer_meetings = customer_meetings.sort_values("startTime")
    for customer, grp in customer_meetings.groupby("customerName"):
        scores = grp["sentimentScore"].astype(float).tolist()
        out.append(
            {
                "customerName": customer,
                "customerDomain": grp["customerDomain"].iloc[0],
                "callCount": int(len(grp)),
                "supportCount": int((grp["callType"] == "support").sum()),
                "externalCount": int((grp["callType"] == "external").sum()),
                "meanScore": float(np.mean(scores)),
                "lastScore": float(scores[-1]),
                "trendSlope": _slope(scores),
                "meetingIds": grp["meetingId"].tolist(),
                "topics": list({t for ts in grp["topicsRaw"] for t in (ts or [])})[:20],
                "negShare": float((grp["sentimentScore"] < 2.5).mean()),
            }
        )
    out.sort(key=lambda r: (r["meanScore"], r["lastScore"]))
    return out


def sentiment_by_topic(meetings: pd.DataFrame) -> list[dict]:
    rows: list[dict] = []
    for topic, grp in meetings.groupby("primaryTopic"):
        rows.append(
            {
                "topic": topic,
                "count": int(len(grp)),
                "meanScore": float(grp["sentimentScore"].mean()),
                "negShare": float((grp["sentimentScore"] < 2.5).mean()),
                "callTypes": grp["callType"].value_counts().to_dict(),
            }
        )
    rows.sort(key=lambda r: r["meanScore"])
    return rows


def weekly_timeseries(meetings: pd.DataFrame) -> list[dict]:
    df = meetings.copy()
    df["week"] = (
        df["startTime"].dt.tz_convert("UTC").dt.tz_localize(None)
        .dt.to_period("W").apply(lambda p: p.start_time.date().isoformat())
    )
    rows: list[dict] = []
    for (week, ct), grp in df.groupby(["week", "callType"]):
        rows.append(
            {
                "week": week,
                "callType": ct,
                "count": int(len(grp)),
                "meanScore": float(grp["sentimentScore"].mean()),
            }
        )
    rows.sort(key=lambda r: (r["week"], r["callType"]))
    return rows


def speaker_divergence(meetings: pd.DataFrame, sentences: pd.DataFrame) -> list[dict]:
    """For meetings with both internal + external speakers, compute the gap
    between internal-side avg sentiment and customer-side avg sentiment."""

    sent = sentences.copy()
    speaker_to_email: dict[str, list[str]] = {}
    for _, m in meetings.iterrows():
        for em in m["allEmails"] or []:
            local, _, dom = em.partition("@")
            local_clean = local.replace(".", " ").replace("-", " ").replace("_", " ")
            speaker_to_email.setdefault(local_clean.lower(), []).append(em)

    rows: list[dict] = []
    for mid, mgrp in sent.groupby("meetingId"):
        meeting = meetings[meetings["meetingId"] == mid]
        if meeting.empty:
            continue
        meeting = meeting.iloc[0]
        if not meeting.get("customerDomain"):
            continue

        emails = [e.lower() for e in (meeting["allEmails"] or [])]
        internal_names: set[str] = set()
        for em in emails:
            local, _, dom = em.partition("@")
            if dom == INTERNAL_DOMAIN:
                internal_names.add(local.replace(".", " ").replace("-", " ").lower())

        def is_internal(speaker_name: str | None) -> bool:
            if not speaker_name:
                return False
            sl = speaker_name.lower()
            return any(name and name in sl for name in internal_names)

        mgrp = mgrp.copy()
        mgrp["isInternal"] = mgrp["speakerName"].apply(is_internal)
        internal = mgrp[mgrp["isInternal"]]
        external = mgrp[~mgrp["isInternal"]]
        if len(internal) < 3 or len(external) < 3:
            continue
        intern_score = _avg_sent(internal["sentimentType"])
        ext_score = _avg_sent(external["sentimentType"])
        rows.append(
            {
                "meetingId": mid,
                "title": meeting["title"],
                "callType": meeting["callType"],
                "customerName": meeting.get("customerName"),
                "internalAvg": intern_score,
                "customerAvg": ext_score,
                "divergence": intern_score - ext_score,
                "sentimentScore": float(meeting["sentimentScore"]),
            }
        )
    rows.sort(key=lambda r: r["divergence"], reverse=True)
    return rows


def narratives(by_type: dict, traj: list[dict], by_topic: list[dict],
               cust: list[dict], div: list[dict]) -> list[dict]:
    """Plain-language interpretations the dashboard surfaces verbatim."""
    out: list[dict] = []

    if by_type:
        ranked = sorted(by_type.items(), key=lambda x: x[1]["meanScore"])
        worst = ranked[0]
        best = ranked[-1]
        out.append(
            {
                "title": "Where the sentiment ceiling is",
                "body": (
                    f"{worst[0].title()} calls average {worst[1]['meanScore']:.2f}/5 "
                    f"({worst[1]['negShare']*100:.0f}% land below 2.5), while "
                    f"{best[0]} averages {best[1]['meanScore']:.2f}. "
                    f"That is the gap leadership is hiring against -- improving the "
                    f"floor on {worst[0]} calls is higher leverage than lifting "
                    f"{best[0]} further."
                ),
            }
        )

    if traj:
        worst_drift = traj[0]
        out.append(
            {
                "title": "Calls that ended worse than they started",
                "body": (
                    f"The biggest within-call sentiment drop was '{worst_drift['title']}' "
                    f"(drift {worst_drift['drift']:+.2f}). Calls that *end* negative "
                    f"are the strongest churn-risk leading indicator -- start there "
                    f"for save plays."
                ),
            }
        )

    if by_topic:
        bottom = by_topic[0]
        out.append(
            {
                "title": "Topics dragging sentiment",
                "body": (
                    f"Topic '{bottom['topic']}' has the lowest average sentiment "
                    f"({bottom['meanScore']:.2f}/5 across {bottom['count']} calls). "
                    f"If product or eng can move just this category, expect the "
                    f"largest upstream NPS / churn-risk lift."
                ),
            }
        )

    if cust:
        falling = [c for c in cust if c["trendSlope"] < -0.2 and c["callCount"] >= 2]
        if falling:
            top = falling[0]
            out.append(
                {
                    "title": "Customers trending down",
                    "body": (
                        f"{len(falling)} accounts have a negative sentiment slope "
                        f"across their last calls. The steepest is "
                        f"{top['customerName']} (slope {top['trendSlope']:+.2f}, "
                        f"last call {top['lastScore']:.2f}/5). These should be the "
                        f"first calls AMs review this week."
                    ),
                }
            )

    if div:
        worst_div = div[0]
        out.append(
            {
                "title": "Are we reading the room?",
                "body": (
                    f"Largest internal/customer sentiment gap on '{worst_div['title']}': "
                    f"internal felt {worst_div['internalAvg']:+.2f} while the customer "
                    f"felt {worst_div['customerAvg']:+.2f}. When internal sentiment "
                    f"is meaningfully higher than the customer's, we are typically "
                    f"missing a churn signal in the moment."
                ),
            }
        )

    return out


def write_outputs(
    out_dir: Path,
    meetings: pd.DataFrame,
    sentences: pd.DataFrame,
) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)

    by_type = by_call_type(meetings)
    traj = trajectory(meetings, sentences)
    cust = customer_sentiment(meetings)
    by_topic = sentiment_by_topic(meetings)
    weekly = weekly_timeseries(meetings)
    div = speaker_divergence(meetings, sentences)
    nar = narratives(by_type, traj, by_topic, cust, div)

    summary = {
        "totalMeetings": int(len(meetings)),
        "byCallType": by_type,
        "totalSentences": int(len(sentences)),
        "averageScore": float(meetings["sentimentScore"].mean()),
        "externalCustomers": int(meetings["customerName"].nunique()),
    }
    from . import jsonsafe

    jsonsafe.write(out_dir / "sentiment_summary.json", summary)
    jsonsafe.write(out_dir / "sentiment_trajectory.json", traj)
    jsonsafe.write(out_dir / "customer_sentiment.json", cust)
    jsonsafe.write(out_dir / "sentiment_by_topic.json", by_topic)
    jsonsafe.write(out_dir / "sentiment_timeseries.json", weekly)
    jsonsafe.write(out_dir / "speaker_divergence.json", div)
    jsonsafe.write(out_dir / "narratives.json", nar)
    return summary


if __name__ == "__main__":
    from .call_type import classify
    from .loader import load_dataset
    from .topics import build_taxonomy, assign_topics

    ds = load_dataset("dataset")
    classified = classify(ds.meetings)
    taxonomy = build_taxonomy(classified)
    assigned = assign_topics(classified, taxonomy)
    summary = write_outputs(Path("web/public/data"), assigned, ds.sentences)
    print(json.dumps(summary, indent=2, default=str))
