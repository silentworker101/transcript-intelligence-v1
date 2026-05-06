import { DriftScatter } from "@/components/Charts";
import { KpiCard, KpiGrid } from "@/components/KpiCards";
import { CallTypeTag, ScoreTag } from "@/components/Tags";
import {
  fmtPct,
  fmtScore,
  loadDivergence,
  loadMeetings,
  loadSentimentSummary,
  loadTrajectory,
} from "@/lib/data";
import Link from "next/link";

export default async function ByTypePage() {
  const [summary, traj, div, meetings] = await Promise.all([
    loadSentimentSummary(),
    loadTrajectory(),
    loadDivergence(),
    loadMeetings(),
  ]);

  const meetingById = new Map(meetings.map((m) => [m.meetingId, m]));

  const types: Array<keyof typeof summary.byCallType> = [
    "support",
    "internal",
    "external",
  ];

  const dropouts = traj.slice(0, 8);
  const positiveDriftShare = traj.filter((t) => t.drift > 0).length / traj.length;

  return (
    <div className="space-y-10">
      <section>
        <div className="section-title">Sentiment</div>
        <h1 className="text-3xl font-semibold tracking-tight">By call type</h1>
        <p className="text-sm text-muted mt-2 max-w-3xl">
          The structural view: what does each call type look like, where does
          sentiment drift inside calls, and where is the internal team reading
          the room differently than the customer?
        </p>
      </section>

      <KpiGrid>
        {types.map((ct) => {
          const v = summary.byCallType[ct];
          if (!v) return null;
          return (
            <KpiCard
              key={ct}
              label={`${ct} mean / share neg`}
              value={`${fmtScore(v.meanScore)}/5`}
              hint={`${v.count} calls · ${fmtPct(v.negShare)} below 2.5 · ${fmtPct(v.posShare)} ≥ 3.5`}
            />
          );
        })}
      </KpiGrid>

      <section className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card">
          <h2 className="font-semibold">Within-call drift</h2>
          <div className="text-xs text-muted mb-2">
            Each dot is a meeting. X = first quartile sentiment, Y = last quartile sentiment.
            Above the diagonal warmed up; below the diagonal cooled down.
          </div>
          <DriftScatter rows={traj} />
        </div>

        <div className="card">
          <h2 className="font-semibold">Calls with the worst drift</h2>
          <div className="text-xs text-muted mb-2">
            Bottom 8 by quartile-to-quartile delta.{" "}
            <span className="text-good">{Math.round(positiveDriftShare * 100)}%</span>{" "}
            of calls improve from start to finish in this dataset, so even the
            worst drifts are modest – but they are the highest-yield save plays.
          </div>
          <table className="table">
            <thead>
              <tr>
                <th>Call</th>
                <th>Type</th>
                <th>First</th>
                <th>Last</th>
                <th>Drift</th>
              </tr>
            </thead>
            <tbody>
              {dropouts.map((t) => (
                <tr key={t.meetingId}>
                  <td>
                    <Link href={`/transcript/${t.meetingId}`}>{t.title}</Link>
                    {t.customerName && (
                      <div className="text-xs text-muted">{t.customerName}</div>
                    )}
                  </td>
                  <td><CallTypeTag ct={t.callType} /></td>
                  <td className="kpi-num">{t.first.toFixed(2)}</td>
                  <td className="kpi-num">{t.last.toFixed(2)}</td>
                  <td className="kpi-num text-bad">{t.drift.toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="card">
        <h2 className="font-semibold">Are we reading the room?</h2>
        <div className="text-xs text-muted mb-3">
          Internal-side sentiment minus customer-side sentiment, computed from
          per-sentence labels. Positive = internal feeling better than the customer.
          Top of this list is where saves slip through.
        </div>
        <table className="table">
          <thead>
            <tr>
              <th>Call</th>
              <th>Customer</th>
              <th>Type</th>
              <th>Internal</th>
              <th>Customer</th>
              <th>Gap</th>
              <th>Score</th>
            </tr>
          </thead>
          <tbody>
            {div.slice(0, 10).map((d) => (
              <tr key={d.meetingId}>
                <td>
                  <Link href={`/transcript/${d.meetingId}`}>{d.title}</Link>
                </td>
                <td>{d.customerName ?? "–"}</td>
                <td><CallTypeTag ct={d.callType} /></td>
                <td className="kpi-num">{d.internalAvg.toFixed(2)}</td>
                <td className="kpi-num">{d.customerAvg.toFixed(2)}</td>
                <td className="kpi-num text-bad">{d.divergence.toFixed(2)}</td>
                <td><ScoreTag score={d.sentimentScore} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="card">
        <h2 className="font-semibold">All meetings</h2>
        <div className="text-xs text-muted mb-3">
          Sortable table of every meeting in the dataset. Click any row to open the transcript + chat.
        </div>
        <div className="max-h-[520px] scrollable">
          <table className="table">
            <thead>
              <tr>
                <th>Meeting</th>
                <th>Type</th>
                <th>Customer</th>
                <th>Topic</th>
                <th>Score</th>
                <th>Date</th>
              </tr>
            </thead>
            <tbody>
              {[...meetings]
                .sort((a, b) => a.startTime.localeCompare(b.startTime))
                .map((m) => (
                  <tr key={m.meetingId}>
                    <td>
                      <Link href={`/transcript/${m.meetingId}`}>{m.title}</Link>
                    </td>
                    <td><CallTypeTag ct={m.callType} /></td>
                    <td>{m.customerName ?? "–"}</td>
                    <td className="text-xs text-muted">{m.primaryTopic}</td>
                    <td><ScoreTag score={m.sentimentScore} /></td>
                    <td className="text-xs text-muted">
                      {new Date(m.startTime).toLocaleDateString()}
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
