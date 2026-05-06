import {
  loadActionItems,
  loadKeyMoments,
  loadMeetings,
  loadTranscript,
} from "@/lib/data";
import OpenAI from "openai";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

type ChatMessage = { role: "user" | "assistant"; content: string };

function buildContext(
  meeting: Awaited<ReturnType<typeof loadMeetings>>[number],
  sentences: Awaited<ReturnType<typeof loadTranscript>>,
  keyMoments: Awaited<ReturnType<typeof loadKeyMoments>>,
  actionItems: Awaited<ReturnType<typeof loadActionItems>>,
) {
  const transcriptText = sentences
    .map((s) => `[${(s.t ?? 0).toFixed(0)}s] ${s.spk}: ${s.txt}`)
    .join("\n");
  const kmText = (Array.isArray(keyMoments) ? keyMoments : [])
    .map((km) => `- (${km.type}) ${km.speaker}: ${km.text}`)
    .join("\n");
  const aiText = (Array.isArray(actionItems) ? actionItems : [])
    .map((a) => `- ${a.owner ?? "?"}: ${a.text}`)
    .join("\n");
  return `MEETING METADATA
title: ${meeting.title}
call type: ${meeting.callType}
customer: ${meeting.customerName ?? "(internal)"}
date: ${meeting.startTime}
duration: ${meeting.durationMin.toFixed(1)} min
overall sentiment: ${meeting.overallSentiment} (${meeting.sentimentScore}/5)
primary topic: ${meeting.primaryTopic}

SUMMARY
${meeting.summary}

ACTION ITEMS
${aiText || "(none)"}

KEY MOMENTS
${kmText || "(none)"}

TRANSCRIPT
${transcriptText}`;
}

export async function POST(req: Request) {
  let body: { meetingId?: string; messages?: ChatMessage[] } = {};
  try {
    body = await req.json();
  } catch {
    return Response.json({ error: "invalid json" }, { status: 400 });
  }
  const { meetingId, messages } = body;
  if (!meetingId || !messages?.length) {
    return Response.json({ error: "meetingId and messages required" }, { status: 400 });
  }

  const meetings = await loadMeetings();
  const meeting = meetings.find((m) => m.meetingId === meetingId);
  if (!meeting) {
    return Response.json({ error: "meeting not found" }, { status: 404 });
  }

  const apiKey = process.env.OPENAI_API_KEY;
  if (!apiKey) {
    const fallback =
      "Chat is offline -- set OPENAI_API_KEY in your environment to enable grounded Q&A.\n\n" +
      `Meeting summary:\n${meeting.summary}`;
    return new Response(fallback, {
      headers: { "content-type": "text/plain; charset=utf-8" },
    });
  }

  const [sentences, keyMoments, actionItems] = await Promise.all([
    loadTranscript(meetingId),
    loadKeyMoments(meetingId),
    loadActionItems(meetingId),
  ]);
  const context = buildContext(meeting, sentences, keyMoments, actionItems);

  const client = new OpenAI({ apiKey });
  const stream = await client.chat.completions.create({
    model: process.env.OPENAI_MODEL ?? "gpt-4o-mini",
    temperature: 0.2,
    stream: true,
    messages: [
      {
        role: "system",
        content:
          "You answer questions strictly about the meeting transcript provided. " +
          "Cite speakers and approximate timestamps when relevant. If the answer " +
          "is not supported by the transcript, say so plainly. Be concise.",
      },
      { role: "system", content: context },
      ...messages,
    ],
  });

  const encoder = new TextEncoder();
  const body$ = new ReadableStream({
    async start(controller) {
      try {
        for await (const chunk of stream) {
          const delta = chunk.choices[0]?.delta?.content;
          if (delta) controller.enqueue(encoder.encode(delta));
        }
      } catch (err) {
        controller.enqueue(
          encoder.encode(`\n\n[stream error: ${(err as Error).message}]`)
        );
      } finally {
        controller.close();
      }
    },
  });

  return new Response(body$, {
    headers: {
      "content-type": "text/plain; charset=utf-8",
      "cache-control": "no-store",
    },
  });
}
