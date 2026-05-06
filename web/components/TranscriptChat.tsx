"use client";

import { useRef, useState } from "react";

type Msg = { role: "user" | "assistant"; content: string };

export function TranscriptChatPlaceholder() {
  return (
    <div className="card flex flex-col h-[480px]">
      <div className="flex items-baseline justify-between mb-2">
        <h2 className="font-semibold">Chat with this transcript</h2>
        <span className="tag tag-mute">enhancement</span>
      </div>
      <div className="flex-1 flex items-center justify-center text-center px-6">
        <div>
          <div className="text-sm text-ink/80 leading-relaxed">
            <span className="font-medium">Coming soon.</span>{" "}
            Ask questions like "what was the customer's biggest concern?" or
            "list every commitment Raj made" and get answers grounded only in
            this meeting.
          </div>
          <div className="text-xs text-muted mt-4 leading-relaxed">
            Wired to OpenAI via{" "}
            <code>app/api/chat/route.ts</code>. Streams responses, no vector DB
            needed at 100-meeting scale. Enable by setting{" "}
            <code>OPENAI_API_KEY</code> in the Vercel project.
          </div>
        </div>
      </div>
      <div className="flex gap-2 border-t border-line pt-3 opacity-50 pointer-events-none">
        <input
          className="flex-1 rounded-lg border border-line px-3 py-2 text-sm bg-paper"
          placeholder="Disabled until API key is configured"
          disabled
        />
        <button className="bg-ink text-paper rounded-lg px-4 py-2 text-sm font-medium" disabled>
          Ask
        </button>
      </div>
    </div>
  );
}

export function TranscriptChat({ meetingId, title }: { meetingId: string; title: string }) {
  const [messages, setMessages] = useState<Msg[]>([
    {
      role: "assistant",
      content: `Ask anything about "${title}" – risk signals, what was decided, action items, who said what.`,
    },
  ]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);

  async function send() {
    const q = input.trim();
    if (!q || busy) return;
    setInput("");
    const next: Msg[] = [...messages, { role: "user", content: q }];
    setMessages(next);
    setBusy(true);

    try {
      const resp = await fetch("/api/chat", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ meetingId, messages: next.slice(1) }),
      });
      if (!resp.body) {
        const data = await resp.json().catch(() => null);
        const text = data?.error
          ? `Could not reach the model: ${data.error}`
          : "Could not reach the model.";
        setMessages([...next, { role: "assistant", content: text }]);
        setBusy(false);
        return;
      }
      const reader = resp.body.getReader();
      const decoder = new TextDecoder();
      let acc = "";
      setMessages([...next, { role: "assistant", content: "" }]);
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        acc += decoder.decode(value, { stream: true });
        setMessages([...next, { role: "assistant", content: acc }]);
        scrollRef.current?.scrollTo({
          top: scrollRef.current.scrollHeight,
          behavior: "smooth",
        });
      }
    } catch (err) {
      setMessages([
        ...next,
        { role: "assistant", content: `Error: ${(err as Error).message}` },
      ]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card flex flex-col h-[480px]">
      <div className="flex items-baseline justify-between mb-2">
        <h2 className="font-semibold">Chat with this transcript</h2>
        <span className="text-xs text-muted">
          gpt-4o-mini · grounded on this meeting only
        </span>
      </div>
      <div ref={scrollRef} className="flex-1 scrollable space-y-3 mb-3 pr-1">
        {messages.map((m, i) => (
          <div
            key={i}
            className={
              m.role === "user"
                ? "ml-auto max-w-[85%] bg-ink text-paper rounded-2xl rounded-br-md px-3 py-2 text-sm"
                : "mr-auto max-w-[90%] bg-paper border border-line rounded-2xl rounded-bl-md px-3 py-2 text-sm whitespace-pre-wrap"
            }
          >
            {m.content || (m.role === "assistant" && busy ? "…" : "")}
          </div>
        ))}
      </div>
      <div className="flex gap-2 border-t border-line pt-3">
        <input
          className="flex-1 rounded-lg border border-line px-3 py-2 text-sm bg-paper focus:outline-none focus:ring-2 focus:ring-accent/40"
          placeholder="What was the customer's biggest concern?"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              send();
            }
          }}
          disabled={busy}
        />
        <button
          className="bg-ink text-paper rounded-lg px-4 py-2 text-sm font-medium disabled:opacity-50"
          disabled={busy || !input.trim()}
          onClick={send}
        >
          {busy ? "…" : "Ask"}
        </button>
      </div>
    </div>
  );
}
