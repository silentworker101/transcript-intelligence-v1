import { TranscriptChat, TranscriptChatPlaceholder } from "@/components/TranscriptChat";
import { CallTypeTag, ScoreTag } from "@/components/Tags";
import {
  loadActionItems,
  loadKeyMoments,
  loadMeetings,
  loadTranscript,
} from "@/lib/data";
import { notFound } from "next/navigation";

export async function generateStaticParams() {
  const meetings = await loadMeetings();
  return meetings.map((m) => ({ id: m.meetingId }));
}

const KM_LABEL: Record<string, string> = {
  churn_signal: "tag-bad",
  technical_issue: "tag-warn",
  concern: "tag-warn",
  positive_pivot: "tag-good",
  decision: "tag-mute",
  commitment: "tag-good",
};

const SENT_COLOR: Record<string, string> = {
  positive: "text-good",
  negative: "text-bad",
  neutral: "text-ink/70",
};

function fmtTime(t: number | null) {
  if (t == null) return "";
  const m = Math.floor(t / 60);
  const s = Math.floor(t - m * 60);
  return `${m}:${s.toString().padStart(2, "0")}`;
}

export default async function TranscriptPage({
  params,
}: {
  params: { id: string };
}) {
  const meetings = await loadMeetings();
  const meeting = meetings.find((m) => m.meetingId === params.id);
  if (!meeting) notFound();

  const [keyMoments, actionItems, sentences] = await Promise.all([
    loadKeyMoments(params.id),
    loadActionItems(params.id),
    loadTranscript(params.id),
  ]);

  return (
    <div className="space-y-8">
      <section>
        <div className="section-title">Transcript</div>
        <h1 className="text-2xl font-semibold tracking-tight">{meeting.title}</h1>
        <div className="text-sm text-muted mt-1 flex items-center gap-3">
          <CallTypeTag ct={meeting.callType} />
          <ScoreTag score={meeting.sentimentScore} />
          <span>{new Date(meeting.startTime).toLocaleString()}</span>
          <span>· {meeting.durationMin.toFixed(1)} min</span>
          {meeting.customerName && <span>· {meeting.customerName}</span>}
        </div>
      </section>

      <section className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="card lg:col-span-2">
          <h2 className="font-semibold mb-2">Summary</h2>
          <p className="text-sm leading-relaxed">{meeting.summary}</p>
          <div className="mt-4 flex flex-wrap gap-2">
            {meeting.topicsRaw.map((t) => (
              <span key={t} className="tag tag-mute">{t}</span>
            ))}
          </div>
        </div>

        <div className="card">
          <h2 className="font-semibold mb-2">Action items</h2>
          {actionItems.length === 0 ? (
            <p className="text-sm text-muted">No action items captured.</p>
          ) : (
            <ul className="space-y-2 text-sm">
              {actionItems.map((a, i) => (
                <li key={i} className="border-b border-line pb-2 last:border-0 last:pb-0">
                  {a.owner && (
                    <div className="text-[11px] uppercase tracking-wider text-muted">
                      {a.owner}
                    </div>
                  )}
                  <div>{a.text}</div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>

      <section className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="card lg:col-span-2">
          <h2 className="font-semibold mb-2">Key moments</h2>
          <ul className="space-y-3">
            {keyMoments.map((km, i) => (
              <li key={i} className="flex gap-3 items-start">
                <span className="text-xs text-muted kpi-num min-w-[44px]">
                  {fmtTime(km.time)}
                </span>
                <span className={`tag ${KM_LABEL[km.type] ?? "tag-mute"}`}>
                  {km.type.replace("_", " ")}
                </span>
                <div className="text-sm leading-relaxed flex-1">
                  <div>{km.text}</div>
                  <div className="text-xs text-muted">– {km.speaker}</div>
                </div>
              </li>
            ))}
          </ul>
        </div>

        {process.env.OPENAI_API_KEY ? (
          <TranscriptChat meetingId={meeting.meetingId} title={meeting.title} />
        ) : (
          <TranscriptChatPlaceholder />
        )}
      </section>

      <section className="card">
        <h2 className="font-semibold mb-3">Full transcript</h2>
        <div className="max-h-[640px] scrollable space-y-1 text-sm">
          {sentences.map((s, i) => (
            <div key={i} className="flex gap-3 items-start">
              <span className="text-xs text-muted kpi-num min-w-[44px]">
                {fmtTime(s.t)}
              </span>
              <span className="text-xs font-semibold min-w-[140px] shrink-0 text-ink/80">
                {s.spk}
              </span>
              <span className={SENT_COLOR[s.snt ?? "neutral"]}>{s.txt}</span>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
