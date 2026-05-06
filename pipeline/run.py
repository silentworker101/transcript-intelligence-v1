"""End-to-end pipeline runner.

Usage:
  python -m pipeline.run --dataset dataset --out web/public/data

Honors:
  PIPELINE_USE_LLM=0   skip OpenAI calls and use deterministic fallbacks.
  OPENAI_API_KEY=...   if set with PIPELINE_USE_LLM!=0, calls gpt-4o-mini.
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import pandas as pd

from pipeline.src import call_type, insights, loader, sentiment, topics
from pipeline.src.llm import llm_enabled


def _to_jsonable(obj):
    if isinstance(obj, pd.Timestamp):
        return obj.isoformat()
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, float):
        import math
        if math.isnan(obj) or math.isinf(obj):
            return None
        return obj
    raise TypeError(f"Not JSON serializable: {type(obj)}")


def _clean(value):
    """Recursively replace NaN/inf with None and pandas Timestamps with iso."""
    import math
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return value
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_clean(v) for v in value]
    if value is pd.NA:
        return None
    return value


def _str_or_none(v):
    if v is None:
        return None
    if isinstance(v, float):
        import math
        if math.isnan(v):
            return None
    if pd.isna(v):
        return None
    return str(v)


def _meetings_to_records(df: pd.DataFrame) -> list[dict]:
    out = []
    for _, row in df.iterrows():
        out.append(
            {
                "meetingId": row["meetingId"],
                "title": row["title"],
                "host": row["host"],
                "startTime": row["startTime"].isoformat() if pd.notna(row["startTime"]) else None,
                "endTime": row["endTime"].isoformat() if pd.notna(row["endTime"]) else None,
                "durationMin": float(row["durationMin"] or 0),
                "callType": row["callType"],
                "callTypeReason": row["callTypeReason"],
                "callTypeSource": row["callTypeSource"],
                "primaryTopic": row["primaryTopic"],
                "secondaryTopics": row["secondaryTopics"],
                "topicConfidence": float(row["topicConfidence"]),
                "clusterId": int(row["clusterId"]),
                "customerName": _str_or_none(row.get("customerName")),
                "customerDomain": _str_or_none(row.get("customerDomain")),
                "internalCount": int(row["internalCount"]),
                "externalCount": int(row["externalCount"]),
                "attendeeCount": int(row["attendeeCount"]),
                "summary": row["summary"],
                "topicsRaw": row["topicsRaw"],
                "overallSentiment": row["overallSentiment"],
                "sentimentScore": float(row["sentimentScore"] or 0),
                "actionItemsCount": int(row["actionItemsCount"]),
                "keyMomentCount": int(row["keyMomentCount"]),
            }
        )
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default="dataset")
    parser.add_argument("--out", default="web/public/data")
    args = parser.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"[pipeline] LLM enabled: {llm_enabled()}")
    print("[pipeline] 1/5 loading dataset")
    ds = loader.load_dataset(args.dataset)
    print(f"           meetings={len(ds.meetings)} sentences={len(ds.sentences)}")

    print("[pipeline] 2/5 classifying call type")
    classified = call_type.classify(ds.meetings)
    print(classified["callType"].value_counts().to_string())

    print("[pipeline] 3/5 building taxonomy + assigning topics")
    taxonomy = topics.build_taxonomy(classified)
    assigned = topics.assign_topics(classified, taxonomy)
    topics.write_outputs(out_dir, taxonomy, assigned)

    print("[pipeline] 4/5 computing sentiment rollups")
    sentiment.write_outputs(out_dir, assigned, ds.sentences)

    print("[pipeline] 5/5 computing bonus insights")
    insights.write_outputs(
        out_dir, assigned, ds.action_items, ds.summaries, ds.key_moments
    )

    # Big enriched record per meeting that the dashboard pages consume.
    from pipeline.src import jsonsafe

    records = _meetings_to_records(assigned)
    jsonsafe.write(out_dir / "meetings.json", records)

    # Per-meeting key moments + action items for transcript drilldowns.
    km_by_meeting: dict[str, list[dict]] = {}
    for _, km in ds.key_moments.iterrows():
        km_by_meeting.setdefault(km["meetingId"], []).append(
            {
                "time": km["time"],
                "type": km["type"],
                "speaker": km["speaker"],
                "text": km["text"],
            }
        )
    jsonsafe.write(out_dir / "key_moments.json", km_by_meeting)

    ai_by_meeting: dict[str, list[dict]] = {}
    for _, ai in ds.action_items.iterrows():
        ai_by_meeting.setdefault(ai["meetingId"], []).append(
            {
                "owner": ai["owner"],
                "text": ai["text"],
                "raw": ai["raw"],
            }
        )
    jsonsafe.write(out_dir / "action_items.json", ai_by_meeting)

    # Transcripts (sentences) per meeting; size is fine at 100 meetings.
    sent_by_meeting: dict[str, list[dict]] = {}
    for _, s in ds.sentences.iterrows():
        sent_by_meeting.setdefault(s["meetingId"], []).append(
            {
                "i": int(s["index"]) if pd.notna(s["index"]) else None,
                "t": float(s["time"]) if pd.notna(s["time"]) else None,
                "spk": _str_or_none(s["speakerName"]),
                "snt": _str_or_none(s["sentimentType"]),
                "txt": s["sentence"],
            }
        )
    jsonsafe.write(out_dir / "transcripts.json", sent_by_meeting, indent=None)

    # Build manifest the dashboard reads first
    manifest = {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "llmEnabled": llm_enabled(),
        "totals": {
            "meetings": int(len(records)),
            "sentences": int(len(ds.sentences)),
            "actionItems": int(len(ds.action_items)),
            "keyMoments": int(len(ds.key_moments)),
            "customers": int(assigned["customerName"].nunique(dropna=True)),
        },
        "callType": classified["callType"].value_counts().to_dict(),
    }
    jsonsafe.write(out_dir / "manifest.json", manifest)
    print(f"[pipeline] wrote {len(list(out_dir.glob('*.json')))} JSON files to {out_dir}")


if __name__ == "__main__":
    main()
