import { callTypeTagClass, sentimentTagClass, tierTagClass } from "@/lib/data";
import type { CallType, ChurnRow } from "@/lib/data";

export function CallTypeTag({ ct }: { ct: CallType }) {
  return <span className={`tag ${callTypeTagClass(ct)}`}>{ct}</span>;
}

export function ScoreTag({ score }: { score: number }) {
  return (
    <span className={`tag ${sentimentTagClass(score)}`}>
      {score.toFixed(2)}/5
    </span>
  );
}

export function TierTag({ tier }: { tier: ChurnRow["tier"] }) {
  return <span className={`tag ${tierTagClass(tier)}`}>{tier}</span>;
}

export function TopicTag({ id }: { id: string }) {
  return <span className="tag tag-mute">{id}</span>;
}
