import { CallTypeTag, ScoreTag, TierTag } from "@/components/Tags";
import {
  fmtPct,
  loadChurn,
  loadCustomerSentiment,
  loadMeetings,
} from "@/lib/data";
import Link from "next/link";

export default async function CustomersPage() {
  const [churn, customerSent, meetings] = await Promise.all([
    loadChurn(),
    loadCustomerSentiment(),
    loadMeetings(),
  ]);

  const sentByName = new Map(customerSent.map((c) => [c.customerName, c]));
  const meetingById = new Map(meetings.map((m) => [m.meetingId, m]));

  return (
    <div className="space-y-10">
      <section>
        <div className="section-title">Account health</div>
        <h1 className="text-3xl font-semibold tracking-tight">Customers</h1>
        <p className="text-sm text-muted mt-2 max-w-3xl">
          Per-account churn risk, sorted from highest to lowest. The drivers
          column tells the AM what is actually pushing the score so they can
          act on the prediction.
        </p>
      </section>

      <section className="card">
        <table className="table">
          <thead>
            <tr>
              <th>Customer</th>
              <th>Tier</th>
              <th>Risk</th>
              <th>Mean</th>
              <th>Last</th>
              <th>Trend</th>
              <th>Calls</th>
              <th>Drivers</th>
            </tr>
          </thead>
          <tbody>
            {churn.map((c) => (
              <tr key={c.customerName} id={c.customerName}>
                <td>
                  <span className="font-medium">{c.customerName}</span>
                  <div className="text-xs text-muted">{c.customerDomain}</div>
                </td>
                <td><TierTag tier={c.tier} /></td>
                <td className="kpi-num">{c.riskScore.toFixed(1)}</td>
                <td><ScoreTag score={c.meanScore} /></td>
                <td><ScoreTag score={c.lastScore} /></td>
                <td className="kpi-num">{c.trendSlope.toFixed(2)}</td>
                <td>{c.callCount}</td>
                <td className="text-xs text-muted">{c.drivers.slice(0, 3).join(" · ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section>
        <h2 className="font-semibold mb-3">Drilldown – meetings per customer</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {churn.slice(0, 8).map((c) => (
            <div key={c.customerName} className="card">
              <div className="flex items-baseline justify-between">
                <div>
                  <div className="font-semibold">{c.customerName}</div>
                  <div className="text-xs text-muted">{c.customerDomain}</div>
                </div>
                <TierTag tier={c.tier} />
              </div>
              <div className="text-xs text-muted mt-2">
                {c.callCount} calls · mean {c.meanScore.toFixed(2)} ·
                {" "}negShare {fmtPct(c.negShare)}
              </div>
              <ul className="text-sm mt-3 space-y-1.5">
                {c.meetingIds.map((mid) => {
                  const m = meetingById.get(mid);
                  if (!m) return null;
                  return (
                    <li key={mid} className="flex items-center justify-between gap-2">
                      <Link href={`/transcript/${mid}`} className="truncate flex-1">
                        {m.title}
                      </Link>
                      <CallTypeTag ct={m.callType} />
                      <ScoreTag score={m.sentimentScore} />
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
