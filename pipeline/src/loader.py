"""Walk the dataset/ folder and produce normalized DataFrames.

We trust the source labels (per-sentence sentiment, per-meeting summary/topics
/keyMoments) and surface them through a clean schema the rest of the pipeline
can consume.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

INTERNAL_DOMAIN = "aegiscloud.com"


@dataclass
class Dataset:
    meetings: pd.DataFrame
    sentences: pd.DataFrame
    turns: pd.DataFrame
    summaries: pd.DataFrame
    key_moments: pd.DataFrame
    action_items: pd.DataFrame


def _read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _customer_domain(emails: list[str]) -> str | None:
    """Return the first non-internal email domain, or None if all internal."""
    for email in emails:
        domain = email.split("@", 1)[-1].lower().strip()
        if domain and domain != INTERNAL_DOMAIN:
            return domain
    return None


def _customer_name_from_domain(domain: str | None) -> str | None:
    if not domain:
        return None
    base = domain.split(".")[0]
    return base.replace("-", " ").replace("_", " ").title()


def load_dataset(dataset_root: str | Path) -> Dataset:
    root = Path(dataset_root)
    meeting_dirs = sorted(p for p in root.iterdir() if p.is_dir())

    meeting_rows: list[dict[str, Any]] = []
    sentence_rows: list[dict[str, Any]] = []
    turn_rows: list[dict[str, Any]] = []
    summary_rows: list[dict[str, Any]] = []
    key_moment_rows: list[dict[str, Any]] = []
    action_rows: list[dict[str, Any]] = []

    for d in meeting_dirs:
        try:
            info = _read_json(d / "meeting-info.json")
            summary = _read_json(d / "summary.json")
            transcript = _read_json(d / "transcript.json")
            speakers = _read_json(d / "speakers.json")
        except FileNotFoundError as e:
            print(f"[loader] skip {d.name}: missing file {e.filename}")
            continue

        mid = info["meetingId"]
        emails: list[str] = info.get("allEmails", [])
        internal_emails = [e for e in emails if e.lower().endswith(f"@{INTERNAL_DOMAIN}")]
        external_emails = [e for e in emails if not e.lower().endswith(f"@{INTERNAL_DOMAIN}")]
        cust_domain = _customer_domain(emails)
        cust_name = _customer_name_from_domain(cust_domain)

        start = pd.to_datetime(info.get("startTime"), utc=True)
        end = pd.to_datetime(info.get("endTime"), utc=True)

        meeting_rows.append(
            {
                "meetingId": mid,
                "title": info.get("title"),
                "host": info.get("host"),
                "organizerEmail": info.get("organizerEmail"),
                "startTime": start,
                "endTime": end,
                "durationMin": info.get("duration"),
                "attendeeCount": len(emails),
                "internalCount": len(internal_emails),
                "externalCount": len(external_emails),
                "customerDomain": cust_domain,
                "customerName": cust_name,
                "allEmails": emails,
                "summary": summary.get("summary", ""),
                "topicsRaw": summary.get("topics", []),
                "overallSentiment": summary.get("overallSentiment"),
                "sentimentScore": summary.get("sentimentScore"),
                "actionItemsCount": len(summary.get("actionItems", [])),
                "keyMomentCount": len(summary.get("keyMoments", [])),
            }
        )

        summary_rows.append(
            {
                "meetingId": mid,
                "summary": summary.get("summary", ""),
                "topicsRaw": summary.get("topics", []),
                "overallSentiment": summary.get("overallSentiment"),
                "sentimentScore": summary.get("sentimentScore"),
            }
        )

        for ai in summary.get("actionItems", []):
            owner, _, body = ai.partition(":")
            action_rows.append(
                {
                    "meetingId": mid,
                    "owner": owner.strip() if body else None,
                    "text": (body.strip() if body else ai.strip()),
                    "raw": ai,
                }
            )

        for km in summary.get("keyMoments", []):
            key_moment_rows.append(
                {
                    "meetingId": mid,
                    "time": km.get("time"),
                    "type": km.get("type"),
                    "speaker": km.get("speaker"),
                    "text": km.get("text"),
                }
            )

        for s in transcript.get("data", []):
            sentence_rows.append(
                {
                    "meetingId": mid,
                    "index": s.get("index"),
                    "speakerName": s.get("speaker_name"),
                    "speakerId": s.get("speaker_id"),
                    "time": s.get("time"),
                    "endTime": s.get("endTime"),
                    "sentimentType": s.get("sentimentType"),
                    "confidence": s.get("averageConfidence"),
                    "sentence": s.get("sentence"),
                }
            )

        for t in speakers:
            turn_rows.append(
                {
                    "meetingId": mid,
                    "speakerName": t.get("speakerName"),
                    "start": t.get("timestamp"),
                    "end": t.get("endTimeTs"),
                    "duration": (t.get("endTimeTs") or 0) - (t.get("timestamp") or 0),
                }
            )

    return Dataset(
        meetings=pd.DataFrame(meeting_rows),
        sentences=pd.DataFrame(sentence_rows),
        turns=pd.DataFrame(turn_rows),
        summaries=pd.DataFrame(summary_rows),
        key_moments=pd.DataFrame(key_moment_rows),
        action_items=pd.DataFrame(action_rows),
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default="dataset")
    args = parser.parse_args()

    ds = load_dataset(args.dataset)
    print(f"meetings: {len(ds.meetings)}")
    print(f"sentences: {len(ds.sentences)}")
    print(f"turns: {len(ds.turns)}")
    print(f"action_items: {len(ds.action_items)}")
    print(f"key_moments: {len(ds.key_moments)}")
    print(ds.meetings.head(3).to_string())
