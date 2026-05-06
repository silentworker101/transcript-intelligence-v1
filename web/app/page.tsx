import { CallTypeBars, TopicBars, WeeklyTrend } from "@/components/Charts";
import { KpiCard, KpiGrid } from "@/components/KpiCards";
import { CallTypeTag, ScoreTag, TierTag } from "@/components/Tags";
import {
  fmtPct,
  fmtScore,
  loadChurn,
  loadInsightsSummary,
  loadManifest,
  loadNarratives,
  loadSentimentSummary,
  loadTopicRows,
  loadWeekly,
} from "@/lib/data";
import Link from "next/link";

export default async function OverviewPage() {
  const [
    manifest,
    summary,
    weekly,
    topicRows,
    narratives,
    insights,
    churn,
  ] = await Promise.all([
    loadManifest(),
    loadSentimentSummary(),
    loadWeekly(),
    loadTopicRows(),
    loadNarratives(),
    loadInsightsSummary(),
    loadChurn(),
  ]);

  const ctRows = (Object.entries(summary.byCallType) as [string, typeof summary.byCallType[keyof typeof summary.byCallType]][]).map(
    ([callType, v]) => ({
      callType,
      meanScore: v.meanScore,
      negShare: v.negShare,
      count: v.count,
    })
  );

  const topRiskCustomers = churn.slice(0, 5);

  return (
    <div className="space-y-10">
      <section>
        <div className="section-title">Overview</div>
        <h1 className="text-3xl font-semibold tracking-tight text-ink">
          What 100 transcripts say about us
        </h1>
        <p className="text-sm text-muted mt-2 max-w-3xl">
          Cross-call signal across {manifest.totals.meetings} meetings,
          {" "}{manifest.totals.sentences.toLocaleString()} sentences, and{" "}
          {manifest.totals.customers} external customers – Feb to Apr 2026. Pipeline
          generated {new Date(manifest.generatedAt).toLocaleString()} ({manifest.llmEnabled ? "LLM on" : "deterministic mode"}).
        </p>
      </section>

      <section>
        <KpiGrid>
          <KpiCard
            label="Avg sentiment"
            value={`${fmtScore(summary.averageScore)}/5`}
            hint={`${manifest.totals.meetings} meetings`}
          />
          <KpiCard
            label="Customers at risk"
            value={insights.customersAtRisk}
            hint={`${insights.criticalCustomers.length} critical`}
          />
          <KpiCard
            label="Action items open"
            value={insights.actionItemsOpen}
            hint={`${insights.actionItemsClosed} closed · ${insights.actionItemsPartial} partial`}
          />
          <KpiCard
            label="Support spikes uncovered"
            value={insights.supportSpikesUncovered}
            hint={`${insights.supportSpikesCovered}/${insights.supportSpikesTotal} reached engineering`}
          />
        </KpiGrid>
      </section>

      <section className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card">
          <div className="flex items-baseline justify-between">
            <h2 className="font-semibold">Sentiment by call type</h2>
            <Link href="/by-type" className="text-xs">drill down →</Link>
          </div>
          <div className="text-xs text-muted mb-2">Mean of meeting-level scores (0–5).</div>
          <CallTypeBars rows={ctRows} />
          <div className="grid grid-cols-3 gap-3 mt-3 text-xs">
            {ctRows.map((r) => (
              <div key={r.callType} className="flex items-center gap-2">
                <CallTypeTag ct={r.callType as never} />
                <span className="text-muted">{r.count} calls · {fmtPct(r.negShare)} ≤2.5</span>
              </div>
            ))}
          </div>
        </div>

        <div className="card">
          <div className="flex items-baseline justify-between">
            <h2 className="font-semibold">Weekly sentiment trend</h2>
            <span className="text-xs text-muted">Mean score per call type per week</span>
          </div>
          <WeeklyTrend rows={weekly} />
        </div>
      </section>

      <section className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="card lg:col-span-2">
          <div className="flex items-baseline justify-between">
            <h2 className="font-semibold">Topics ranked by sentiment</h2>
            <Link href="/topics" className="text-xs">topic explorer →</Link>
          </div>
          <div className="text-xs text-muted mb-3">
            The lowest bars are the topics dragging account health.
          </div>
          <TopicBars rows={topicRows} />
        </div>

        <div className="card">
          <h2 className="font-semibold">So what?</h2>
          <div className="text-xs text-muted mb-3">
            Auto-generated narratives the panel reads with the chart.
          </div>
          <ul className="space-y-3">
            {narratives.map((n) => (
              <li key={n.title}>
                <div className="text-sm font-semibold">{n.title}</div>
                <div className="text-sm text-ink/80 mt-0.5 leading-relaxed">{n.body}</div>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section className="card">
        <div className="flex items-baseline justify-between">
          <h2 className="font-semibold">Top accounts at risk</h2>
          <Link href="/insights" className="text-xs">all insights →</Link>
        </div>
        <table className="table mt-2">
          <thead>
            <tr>
              <th>Customer</th>
              <th>Tier</th>
              <th>Risk</th>
              <th>Last call</th>
              <th>Slope</th>
              <th>Drivers</th>
              <th>Calls</th>
            </tr>
          </thead>
          <tbody>
            {topRiskCustomers.map((c) => (
              <tr key={c.customerName}>
                <td>
                  <Link href={`/customers#${c.customerName}`}>{c.customerName}</Link>
                  <div className="text-xs text-muted">{c.customerDomain}</div>
                </td>
                <td><TierTag tier={c.tier} /></td>
                <td className="kpi-num">{c.riskScore.toFixed(1)}</td>
                <td><ScoreTag score={c.lastScore} /></td>
                <td className="kpi-num">{c.trendSlope.toFixed(2)}</td>
                <td className="text-xs text-muted">{c.drivers.slice(0, 2).join(" · ")}</td>
                <td>{c.callCount}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
