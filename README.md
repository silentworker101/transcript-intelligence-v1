# Transcript Intelligence

Turn raw call transcripts into decision-ready insights for support, customer success, product, and engineering teams.

A two-layer system:

- **`pipeline/`** – Python NLP pipeline that ingests structured call transcripts and produces ~19 JSON insight files.
- **`web/`** – Next.js 14 dashboard (Vercel-ready) that visualizes the precomputed insights and offers an optional OpenAI-backed chat over individual transcripts.

The dashboard ships with insights baked in (`web/public/data/*.json` is committed), so it runs without re-executing the pipeline.

---

## Features

- **Call-type classification** – every meeting tagged as `internal`, `support`, or `external` from email domains and title patterns, with an LLM tiebreaker for ambiguous cases.
- **Topic taxonomy** – 15 canonical themes (Outage & Reliability, Compliance & Audit, Renewal & Expansion, Billing & Pricing, Onboarding & Adoption, Product Bug, Feature Request, Roadmap & Planning, Account Health & Escalation, Security & Threat Detection, Integrations & Connectivity, Identity & Access Management, Internal Operations, Competitive Intelligence, Product Feedback). Multi-label assignment with confidence scores.
- **Sentiment analytics** – distributions by call type, within-call drift (first quartile vs last), per-customer trends with linear slope, topic-vs-sentiment heatmap, internal/customer side divergence, weekly time series.
- **Churn risk scoring** – 0–100 score per external customer combining churn-signal moments, sentiment trajectory, last-call score, and negative-bucket share. Tiered `critical / elevated / watch / healthy` with reasons.
- **Action-item follow-through** – tracks every action item against the next same-party meeting and labels it `closed / partial / no_evidence / stalled`.
- **Support → Engineering bridge** – flags weeks where 2+ support calls hit the same theme without a corresponding internal engineering meeting in the ±7-day window.
- **Per-transcript drill-down** – full transcript with sentence-level sentiment coloring, key-moments timeline, action items, and an optional chat panel.
- **Auto-generated narratives** – plain-language interpretations of every chart, written from the actual numbers.

---

## Architecture

```
dataset/                 pipeline/ (Python, offline)        web/ (Next.js, Vercel)
─────────                ──────────────────────────         ──────────────────────
meeting folders   ──>    loader → call_type → topics  ──>   public/data/*.json
                         → sentiment → insights → run        │
                                                             ├─ overview / by-type / customers
                                                             ├─ topics / insights
                                                             └─ /transcript/[id] + /api/chat
```

Heavy NLP runs offline. The dashboard is fully static-rendered. The single dynamic surface is `/api/chat`, which calls OpenAI only when an API key is configured.

---

## Quick start

```bash
# 1. Pipeline (Python 3.11+)
pip install -r pipeline/requirements.txt
python -m pipeline.run --dataset dataset --out web/public/data

# 2. Dashboard (Node 18+)
cd web
npm install
npm run dev          # http://localhost:3000
```

To enable LLM-judged paths (taxonomy collapse, ambiguous classifications, action-item closure judgement, transcript chat):

```bash
export OPENAI_API_KEY=sk-...
export OPENAI_MODEL=gpt-4o-mini   # optional
```

With `PIPELINE_USE_LLM=0` or no key, every step has a deterministic keyword/heuristic fallback so the pipeline always produces output.

---

## Input schema

The pipeline walks `dataset/<meetingId>/` looking for these files:

| File | Required keys |
|---|---|
| `meeting-info.json` | `meetingId`, `title`, `host`, `allEmails[]`, `startTime`, `endTime`, `duration` |
| `summary.json` | `summary`, `topics[]`, `actionItems[]`, `keyMoments[]`, `overallSentiment`, `sentimentScore` |
| `transcript.json` | `data[]` with `sentence`, `speaker_name`, `sentimentType`, `time`, `endTime` |
| `speakers.json` | array of `{speakerName, timestamp, endTimeTs}` |
| `speaker-meta.json` | `{speakerId: speakerName}` |
| `events.json` | join/leave events |

Missing files in a meeting folder are logged and skipped, not fatal.

---

## How it works

### Topic categorization (hybrid)

Order is deliberate: cheap and deterministic first, LLM only where it earns its keep.

1. **Call-type rules** in `pipeline/src/call_type.py` – email-domain checks plus title regex. With the bundled sample, rules resolved 100/100 meetings without invoking the LLM tiebreaker.
2. **Canonical taxonomy** in `pipeline/src/topics.py` – either LLM-collapses the union of source `topics[]` arrays into 10–15 themes, or uses a curated default tuned to observed evidence.
3. **TF-IDF + KMeans clustering** on `title + summary + topicsRaw` runs alongside as a structural sanity check; the cluster id is fed to the assignment LLM as a hint and persisted as `clusterId` for disagreement analysis.
4. **Multi-label assignment** – each meeting gets a `primaryTopic` and 0–3 `secondaryTopics` with a confidence score. The keyword-matching fallback is reproducible without an API key.

Pure clustering on small datasets is unstable; pure LLM is opaque. Hybrid gives reproducibility plus judgement, with a built-in disagreement signal.

### Sentiment trends

Implemented in `pipeline/src/sentiment.py`. Each chart is paired with a written narrative in `narratives.json` so interpretations ship alongside the visuals:

- Distribution + share negative/positive by call type.
- Within-call trajectory: first-quartile vs last-quartile per-sentence sentiment.
- Per-customer rollup with sentiment slope across calls.
- Topic-vs-sentiment ranking — the floors and ceilings.
- Internal/customer side divergence inside the same call.
- Weekly time series by call type.

### Insights

Implemented in `pipeline/src/insights.py`:

1. **Churn risk per customer (0–100)** – `0.40 * churn_signal_count + 0.25 * sentiment_slope + 0.20 * inverted_last_score + 0.15 * negative_share`, normalized to 100. Tiered with explicit drivers.
2. **Action-item follow-through** – for each action item, find the next same-customer call (or next internal meeting in 14 days) and judge whether the item closed, partially landed, or vanished. LLM-judged when a key is set; keyword-heuristic fallback otherwise.
3. **Support → Engineering bridge** – per `(week, primary_topic)` pair where 2+ support calls hit the same theme, check whether any internal engineering meeting in `[-2, +7]` days covered the same topic. Uncovered spikes are customer pain not on the engineering radar yet.

Three additional insights are documented in [`docs/described-insights.md`](docs/described-insights.md) (AM Coaching Scorecard, Knowledge-Base Gap Detector, Renewal Probability Model).

---

## Output artifacts

`web/public/data/` (~19 files):

| File | Contents |
|---|---|
| `manifest.json` | `generatedAt`, totals, LLM mode flag |
| `meetings.json` | one row per meeting, fully enriched |
| `categories.json` | canonical 15-theme taxonomy with definitions + keywords |
| `topic_assignments.json` | per-meeting primary + secondary labels + confidence |
| `topic_examples.json` | top representative meetings per topic |
| `sentiment_summary.json` | KPIs + by-call-type aggregates |
| `sentiment_trajectory.json` | per-meeting first-vs-last drift |
| `sentiment_by_topic.json` | per-topic mean + negative share |
| `sentiment_timeseries.json` | weekly buckets by call type |
| `customer_sentiment.json` | per-customer mean / last / slope |
| `speaker_divergence.json` | internal vs customer side per call |
| `narratives.json` | written interpretations of each finding |
| `churn_risk.json` | ranked customer risk table with drivers |
| `action_followup.json` | action-item closure judgements |
| `support_eng_bridge.json` | covered/uncovered support spikes |
| `insights_summary.json` | KPI counts for the overview page |
| `transcripts.json`, `key_moments.json`, `action_items.json` | drill-down payloads keyed by `meetingId` |

---

## Deployment

The two-layer split is what makes Vercel viable:

- The pipeline never runs inside a serverless function. It runs locally or in CI and writes JSON.
- The dashboard is a static-rendered Next.js 14 app reading those JSON files at build time. Hobby tier handles it.
- The optional `/api/chat` route is the only runtime LLM path. It loads a single transcript into context and streams a response, well under the 60s function timeout.

```bash
cd web
vercel link
vercel env add OPENAI_API_KEY production   # only needed for chat
vercel --prod
```

Re-running the pipeline = commit to `web/public/data/` + auto-deploy. No serverless cold-start tax. See [`docs/deploy.md`](docs/deploy.md) for the GitHub Actions option.

---

## Configuration

Three values are tuned to the bundled sample dataset and may need adjustment for other datasets:

| Where | What | Why change it |
|---|---|---|
| [`pipeline/src/loader.py`](pipeline/src/loader.py) | `INTERNAL_DOMAIN = "aegiscloud.com"` | Identifies internal-vs-external attendees |
| [`pipeline/src/sentiment.py`](pipeline/src/sentiment.py) | same constant | Used by speaker-divergence calc |
| [`pipeline/src/call_type.py`](pipeline/src/call_type.py) | title regex hints | Tunes classification accuracy on dataset-specific title conventions |

The taxonomy in [`pipeline/src/topics.py`](pipeline/src/topics.py) self-corrects via the keyword fallback. With `OPENAI_API_KEY` set, `build_taxonomy` rebuilds 10–15 themes from the actual `topics[]` arrays automatically.

---

## Tech stack

- **Pipeline**: Python 3.11, pandas, scikit-learn (TF-IDF + KMeans), pydantic for schema validation, OpenAI SDK.
- **Dashboard**: Next.js 14 App Router, Tailwind CSS, Recharts, server components reading static JSON.
- **Chat**: OpenAI Chat Completions with streaming; no vector DB needed at this scale.
- **Storage**: static JSON files. Postgres/Neon recommended above ~10k transcripts.

---

## Trade-offs

- **Trusts source labels.** Per-sentence sentiment, summaries, key moments, and topics are taken as ground truth. A validation pass against an LLM judge on a 10% sample would be the next step before relying on these in production.
- **TF-IDF + KMeans instead of embeddings + HDBSCAN.** At 100 documents, the difference is within noise. At 10×+ scale, switch to sentence-transformer embeddings.
- **Single-pass topic assignment.** A second pass for low-confidence (`< 0.6`) results would improve recall.
- **Static JSON.** Fine until ~10k transcripts; move to Postgres for richer filtering and incremental updates after that.

---

