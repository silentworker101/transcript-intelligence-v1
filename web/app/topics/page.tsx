import { CallTypeTag, ScoreTag } from "@/components/Tags";
import {
  fmtPct,
  loadCategories,
  loadTopicExamples,
  loadTopicRows,
} from "@/lib/data";
import Link from "next/link";

export default async function TopicsPage() {
  const [categories, examples, rows] = await Promise.all([
    loadCategories(),
    loadTopicExamples(),
    loadTopicRows(),
  ]);

  const rowMap = new Map(rows.map((r) => [r.topic, r]));

  return (
    <div className="space-y-10">
      <section>
        <div className="section-title">Taxonomy</div>
        <h1 className="text-3xl font-semibold tracking-tight">Topics</h1>
        <p className="text-sm text-muted mt-2 max-w-3xl">
          The 15 canonical themes meetings collapse into. Each card shows the
          definition, average sentiment for that theme, and the most representative
          examples – click any to open the transcript with chat.
        </p>
      </section>

      <section className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {categories.map((cat) => {
          const stat = rowMap.get(cat.id);
          const items = examples[cat.id] ?? [];
          return (
            <div key={cat.id} className="card">
              <div className="flex items-baseline justify-between">
                <div>
                  <div className="font-semibold">{cat.label}</div>
                  <div className="text-xs text-muted">{cat.id}</div>
                </div>
                {stat && (
                  <div className="text-right">
                    <ScoreTag score={stat.meanScore} />
                    <div className="text-xs text-muted mt-1">
                      {stat.count} calls · {fmtPct(stat.negShare)} ≤2.5
                    </div>
                  </div>
                )}
              </div>
              <p className="text-sm text-ink/80 mt-3 leading-relaxed">{cat.description}</p>
              <div className="flex flex-wrap gap-1.5 mt-3">
                {cat.keywords.slice(0, 6).map((kw) => (
                  <span key={kw} className="tag tag-mute">{kw}</span>
                ))}
              </div>
              {items.length > 0 && (
                <div className="mt-4 border-t border-line pt-3">
                  <div className="text-[11px] uppercase tracking-wider text-muted mb-2">
                    Examples
                  </div>
                  <ul className="space-y-1.5 text-sm">
                    {items.slice(0, 3).map((x) => (
                      <li key={x.meetingId} className="flex items-center gap-2">
                        <CallTypeTag ct={x.callType} />
                        <Link href={`/transcript/${x.meetingId}`} className="flex-1 truncate">
                          {x.title}
                        </Link>
                        <span className="text-xs text-muted">
                          conf {x.confidence.toFixed(2)}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          );
        })}
      </section>
    </div>
  );
}
