import { promises as fs } from "node:fs";
import path from "node:path";

const DATA_DIR = path.join(process.cwd(), "public", "data");

async function readJson<T>(file: string): Promise<T> {
  const full = path.join(DATA_DIR, file);
  const buf = await fs.readFile(full, "utf-8");
  return JSON.parse(buf) as T;
}

export type CallType = "internal" | "support" | "external";

export type Meeting = {
  meetingId: string;
  title: string;
  host: string;
  startTime: string;
  endTime: string;
  durationMin: number;
  callType: CallType;
  callTypeReason: string;
  callTypeSource: "rule" | "llm" | "fallback";
  primaryTopic: string;
  secondaryTopics: string[];
  topicConfidence: number;
  clusterId: number;
  customerName: string | null;
  customerDomain: string | null;
  internalCount: number;
  externalCount: number;
  attendeeCount: number;
  summary: string;
  topicsRaw: string[];
  overallSentiment: string;
  sentimentScore: number;
  actionItemsCount: number;
  keyMomentCount: number;
};

export type Category = {
  id: string;
  label: string;
  description: string;
  keywords: string[];
};

export type CustomerSentiment = {
  customerName: string;
  customerDomain: string;
  callCount: number;
  supportCount: number;
  externalCount: number;
  meanScore: number;
  lastScore: number;
  trendSlope: number;
  meetingIds: string[];
  topics: string[];
  negShare: number;
};

export type TrajectoryRow = {
  meetingId: string;
  title: string;
  callType: CallType;
  customerName: string | null;
  first: number;
  last: number;
  drift: number;
  sentimentScore: number;
};

export type TopicRow = {
  topic: string;
  count: number;
  meanScore: number;
  negShare: number;
  callTypes: Record<string, number>;
};

export type WeeklyRow = {
  week: string;
  callType: CallType;
  count: number;
  meanScore: number;
};

export type DivergenceRow = {
  meetingId: string;
  title: string;
  callType: CallType;
  customerName: string | null;
  internalAvg: number;
  customerAvg: number;
  divergence: number;
  sentimentScore: number;
};

export type ChurnRow = {
  customerName: string;
  customerDomain: string;
  callCount: number;
  meanScore: number;
  lastScore: number;
  trendSlope: number;
  churnSignals: number;
  concernSignals: number;
  negShare: number;
  riskScore: number;
  tier: "critical" | "elevated" | "watch" | "healthy";
  drivers: string[];
  meetingIds: string[];
};

export type FollowupRow = {
  meetingId: string;
  title: string;
  owner: string | null;
  text: string;
  status: "closed" | "partial" | "no_evidence" | "no_followup_call" | "stalled";
  evidence: string;
  followupMeetingId: string | null;
  followupTitle: string | null;
  daysToFollowup: number | null;
};

export type BridgeRow = {
  weekStart: string;
  topic: string;
  supportCallCount: number;
  supportMeetingIds: string[];
  internalCallsOnSameTopic: number;
  internalMeetingIds: string[];
  covered: boolean;
  exampleSupportTitle: string;
};

export type Manifest = {
  generatedAt: string;
  llmEnabled: boolean;
  totals: {
    meetings: number;
    sentences: number;
    actionItems: number;
    keyMoments: number;
    customers: number;
  };
  callType: Record<CallType, number>;
};

export type SentimentSummary = {
  totalMeetings: number;
  byCallType: Record<
    CallType,
    {
      count: number;
      meanScore: number;
      medianScore: number;
      stdScore: number;
      negShare: number;
      posShare: number;
      buckets: Record<string, number>;
    }
  >;
  totalSentences: number;
  averageScore: number;
  externalCustomers: number;
};

export type Narrative = { title: string; body: string };

export type InsightsSummary = {
  customersAtRisk: number;
  criticalCustomers: string[];
  totalActionItems: number;
  actionItemsClosed: number;
  actionItemsPartial: number;
  actionItemsOpen: number;
  supportSpikesTotal: number;
  supportSpikesCovered: number;
  supportSpikesUncovered: number;
};

export type KeyMoment = {
  time: number;
  type: string;
  speaker: string;
  text: string;
};

export type ActionItem = { owner: string | null; text: string; raw: string };

export type Sentence = {
  i: number | null;
  t: number | null;
  spk: string | null;
  snt: "positive" | "neutral" | "negative" | null;
  txt: string;
};

export const loadManifest = () => readJson<Manifest>("manifest.json");
export const loadMeetings = () => readJson<Meeting[]>("meetings.json");
export const loadCategories = () => readJson<Category[]>("categories.json");
export const loadSentimentSummary = () =>
  readJson<SentimentSummary>("sentiment_summary.json");
export const loadTrajectory = () =>
  readJson<TrajectoryRow[]>("sentiment_trajectory.json");
export const loadTopicRows = () =>
  readJson<TopicRow[]>("sentiment_by_topic.json");
export const loadWeekly = () =>
  readJson<WeeklyRow[]>("sentiment_timeseries.json");
export const loadCustomerSentiment = () =>
  readJson<CustomerSentiment[]>("customer_sentiment.json");
export const loadDivergence = () =>
  readJson<DivergenceRow[]>("speaker_divergence.json");
export const loadChurn = () => readJson<ChurnRow[]>("churn_risk.json");
export const loadFollowups = () => readJson<FollowupRow[]>("action_followup.json");
export const loadBridge = () => readJson<BridgeRow[]>("support_eng_bridge.json");
export const loadInsightsSummary = () =>
  readJson<InsightsSummary>("insights_summary.json");
export const loadNarratives = () => readJson<Narrative[]>("narratives.json");
export const loadTopicExamples = () =>
  readJson<Record<string, Array<{ meetingId: string; title: string; callType: CallType; summary: string; confidence: number }>>>(
    "topic_examples.json"
  );

export async function loadKeyMoments(meetingId: string): Promise<KeyMoment[]> {
  const all = await readJson<Record<string, KeyMoment[]>>("key_moments.json");
  return all[meetingId] ?? [];
}

export async function loadActionItems(meetingId: string): Promise<ActionItem[]> {
  const all = await readJson<Record<string, ActionItem[]>>("action_items.json");
  return all[meetingId] ?? [];
}

export async function loadTranscript(meetingId: string) {
  const all = await readJson<Record<string, Sentence[]>>("transcripts.json");
  return all[meetingId] ?? [];
}

export function tierTagClass(tier: ChurnRow["tier"]) {
  switch (tier) {
    case "critical":
      return "tag-bad";
    case "elevated":
      return "tag-warn";
    case "watch":
      return "tag-mute";
    default:
      return "tag-good";
  }
}

export function callTypeTagClass(ct: CallType) {
  switch (ct) {
    case "support":
      return "tag-warn";
    case "external":
      return "tag-good";
    default:
      return "tag-mute";
  }
}

export function sentimentTagClass(score: number) {
  if (score >= 3.8) return "tag-good";
  if (score >= 2.8) return "tag-warn";
  return "tag-bad";
}

export function fmtScore(v: number, digits = 2) {
  return v.toFixed(digits);
}
export function fmtPct(v: number, digits = 0) {
  return `${(v * 100).toFixed(digits)}%`;
}
export function fmtDate(iso: string) {
  return new Date(iso).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
  });
}
