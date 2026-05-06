import { CallTypeTag, ScoreTag, TierTag } from "@/components/Tags";
import {
  loadBridge,
  loadChurn,
  loadFollowups,
  loadInsightsSummary,
  loadMeetings,
} from "@/lib/data";
import Link from "next/link";

const STATUS_LABEL: Record<string, string> = {
  closed: "closed",
  partial: "partial",
  no_evidence: "no evidence",
  no_followup_call: "no follow-up call",
  stalled: "stalled",
};

const STATUS_TAG: Record<string, string> = {
  closed: "tag-good",
  partial: "tag-mute",
  no_evidence: "tag-warn",
  no_followup_call: "tag-warn",
  stalled: "tag-bad",
};

export default async function InsightsPage() {
  const [insights, churn, followups, bridge, meetings] = await Promise.all([
    loadInsightsSummary(),
    loadChurn(),
    loadFollowups(),
    loadBridge(),
    loadMeetings(),
  ]);
  const meetingById = new Map(meetings.map((m) => [m.meetingId, m]));

  const visibleFollowups = [...followups]
    .sort((a, b) => {
      const order = ["stalled", "no_followup_call", "no_evidence", "partial", "closed"];
      return order.indexOf(a.status) - order.indexOf(b.status);
    })
    .slice(0, 30);

  return (
    <div className="space-y-10">
      <section>
        <div className="section-title">Bonus insights</div>
        <h1 className="text-3xl font-semibold tracking-tight">Insights</h1>
        <p className="text-sm text-muted mt-2 max-w-3xl">
          Three implemented insights that leverage cross-call structure: per-customer
          churn risk, action-item follow-through, and a support → engineering bridge
          to spot pain that hasn’t reached the engineering radar.
        </p>
      </section>

      <section className="card">
        <div className="flex items-baseline justify-between">
          <div>
            <h2 className="font-semibold">1. Churn risk by customer</h2>
            <div className="text-xs text-muted">
              Score 0–100. Components: 40% churn-signal moments, 25% sentiment slope,
              20% inverted last score, 15% negative-bucket share.
            </div>
          </div>
          <div className="text-xs text-muted">{insights.customersAtRisk} elevated+ · {insights.criticalCustomers.length} critical</div>
        </div>
        <table className="table mt-3">
          <thead>
            <tr>
              <th>Customer</th>
              <th>Tier</th>
              <th>Risk</th>
              <th>Last</th>
              <th>Drivers</th>
              <th>Calls</th>
            </tr>
          </thead>
          <tbody>
            {churn.filter((c) => c.tier !== "healthy").map((c) => (
              <tr key={c.customerName}>
                <td>
                  <Link href={`/customers#${c.customerName}`}>{c.customerName}</Link>
                  <div className="text-xs text-muted">{c.customerDomain}</div>
                </td>
                <td><TierTag tier={c.tier} /></td>
                <td className="kpi-num">{c.riskScore.toFixed(1)}</td>
                <td><ScoreTag score={c.lastScore} /></td>
                <td className="text-xs text-muted">{c.drivers.join(" · ")}</td>
                <td>{c.callCount}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="card">
        <div className="flex items-baseline justify-between">
          <h2 className="font-semibold">2. Action-item follow-through</h2>
          <div className="text-xs text-muted">
            {insights.actionItemsClosed} closed · {insights.actionItemsPartial} partial · {insights.actionItemsOpen} open
          </div>
        </div>
        <div className="text-xs text-muted mb-3">
          For each action item, we look at the next call with the same customer
          (or next internal meeting within 14 days) and judge whether the action
          was carried forward. With <code>OPENAI_API_KEY</code> set, the judgement is LLM-based; otherwise a keyword heuristic.
        </div>
        <div className="max-h-[480px] scrollable">
          <table className="table">
            <thead>
              <tr>
                <th>Origin call</th>
                <th>Owner</th>
                <th>Action item</th>
                <th>Status</th>
                <th>Follow-up</th>
              </tr>
            </thead>
            <tbody>
              {visibleFollowups.map((f, idx) => (
                <tr key={`${f.meetingId}-${idx}`}>
                  <td>
                    <Link href={`/transcript/${f.meetingId}`}>{f.title}</Link>
                  </td>
                  <td>{f.owner ?? "–"}</td>
                  <td className="text-sm max-w-md">{f.text}</td>
                  <td>
                    <span className={`tag ${STATUS_TAG[f.status] ?? "tag-mute"}`}>
                      {STATUS_LABEL[f.status] ?? f.status}
                    </span>
                  </td>
                  <td>
                    {f.followupMeetingId ? (
                      <Link href={`/transcript/${f.followupMeetingId}`}>
                        {f.followupTitle}
                      </Link>
                    ) : (
                      <span className="text-muted text-xs">none</span>
                    )}
                    {f.daysToFollowup != null && (
                      <div className="text-xs text-muted">+{f.daysToFollowup}d</div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="card">
        <div className="flex items-baseline justify-between">
          <h2 className="font-semibold">3. Support → Engineering bridge</h2>
          <div className="text-xs text-muted">
            {insights.supportSpikesCovered}/{insights.supportSpikesTotal} support spikes covered by engineering
          </div>
        </div>
        <div className="text-xs text-muted mb-3">
          When 2+ support calls hit the same theme in the same week, did any internal
          engineering meeting in a [-2, +7] day window cover the same theme?
          Uncovered spikes are customer pain not on the eng radar yet.
        </div>
        <table className="table">
          <thead>
            <tr>
              <th>Week</th>
              <th>Topic</th>
              <th>Support calls</th>
              <th>Internal coverage</th>
              <th>Status</th>
              <th>Example support call</th>
            </tr>
          </thead>
          <tbody>
            {bridge.map((b) => (
              <tr key={`${b.weekStart}-${b.topic}`}>
                <td>{b.weekStart}</td>
                <td>{b.topic}</td>
                <td>{b.supportCallCount}</td>
                <td>{b.internalCallsOnSameTopic}</td>
                <td>
                  <span className={`tag ${b.covered ? "tag-good" : "tag-bad"}`}>
                    {b.covered ? "covered" : "uncovered"}
                  </span>
                </td>
                <td className="text-sm">{b.exampleSupportTitle}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
