import { useMutation } from "@tanstack/react-query";
import { Bot, ChevronDown, Send, Wrench } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { api } from "../api/client";
import type { AgentAnswer, AgentStep } from "../api/types";
import { PageHeader } from "../components/ui";

interface Message {
  role: "user" | "assistant";
  content: string;
  steps?: AgentStep[];
  error?: boolean;
}

const EXAMPLES = [
  "How many workers without a helmet this week?",
  "Which area had the most violations last week, and what do the rules say we should do?",
  "How many high severity incidents are still open?",
  "Combien d'entrées en zone dangereuse sous la grue hier ?",
];

function Steps({ steps }: { steps: AgentStep[] }) {
  const [open, setOpen] = useState(false);
  if (!steps.length) return null;
  return (
    <div className="mt-2 text-xs">
      <button onClick={() => setOpen(!open)} className="flex items-center gap-1 text-slate-500 hover:text-slate-800">
        <Wrench size={12} /> {steps.length} tool call(s), how I found this <ChevronDown size={12} className={open ? "rotate-180" : ""} />
      </button>
      {open && (
        <ol className="mt-2 space-y-2">
          {steps.map((s, n) => (
            <li key={n} className="rounded-xl bg-white p-3 font-mono ring-1 ring-slate-100">
              <p className="font-semibold text-slate-700">{s.tool}({JSON.stringify(s.args)})</p>
              <pre className="mt-1 max-h-40 overflow-auto whitespace-pre-wrap text-slate-500">{JSON.stringify(s.result, null, 1)}</pre>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

export function Assistant() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const end = useRef<HTMLDivElement>(null);

  const ask = useMutation({
    mutationFn: (question: string) =>
      api.post<AgentAnswer>("/ask", {
        question,
        history: messages.filter((m) => !m.error).map((m) => ({ role: m.role, content: m.content })),
      }),
    onSuccess: (res) => setMessages((m) => [...m, { role: "assistant", content: res.answer, steps: res.steps }]),
    onError: (e) => setMessages((m) => [...m, { role: "assistant", content: e instanceof Error ? e.message : "Error", error: true }]),
  });

  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, ask.isPending]);

  const send = (question: string) => {
    if (!question.trim() || ask.isPending) return;
    setMessages((m) => [...m, { role: "user", content: question }]);
    setInput("");
    ask.mutate(question);
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    send(input);
  };

  return (
    <div className="flex h-[calc(100vh-8.5rem)] flex-col">
      <PageHeader
        eyebrow="Ask the data"
        title="Assistant"
        subtitle="Ask about the incidents and the site safety rules, in English or French. Numbers always come from the database, never from memory."
      />
      <div className="card flex-1 overflow-y-auto p-6">
        {messages.length === 0 && (
          <div className="mx-auto max-w-xl py-10 text-center">
            <span className="mx-auto flex h-11 w-11 items-center justify-center rounded-full border border-slate-200 text-slate-500"><Bot size={20} strokeWidth={1.75} /></span>
            <p className="mt-4 text-sm text-slate-500">Try one of these</p>
            <div className="mt-5 grid gap-2">
              {EXAMPLES.map((q) => (
                <button key={q} onClick={() => send(q)} className="rounded-xl border border-slate-200 px-4 py-2.5 text-left text-sm text-slate-700 transition-colors hover:border-slate-300 hover:bg-slate-50">
                  {q}
                </button>
              ))}
            </div>
          </div>
        )}
        <div className="space-y-4">
          {messages.map((m, n) => (
            <div key={n} className={m.role === "user" ? "flex justify-end" : "flex justify-start"}>
              <div
                className={`max-w-[75%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed whitespace-pre-wrap ${
                  m.role === "user" ? "bg-slate-900 text-white" : m.error ? "bg-brand-50 text-brand-700" : "bg-slate-50 text-slate-800 ring-1 ring-slate-100"
                }`}
              >
                {m.content}
                {m.steps && <Steps steps={m.steps} />}
              </div>
            </div>
          ))}
          {ask.isPending && <div className="text-sm text-slate-500">Looking at the data...</div>}
        </div>
        <div ref={end} />
      </div>
      <form onSubmit={submit} className="mt-4 flex gap-2 rounded-full border border-slate-200 bg-white p-1.5 pl-5 focus-within:border-slate-400">
        <input className="w-full bg-transparent text-sm outline-none placeholder:text-slate-400" placeholder="Ask a question" value={input} onChange={(e) => setInput(e.target.value)} aria-label="Question" />
        <button className="btn-primary" disabled={ask.isPending || !input.trim()}>
          <Send size={16} /> Send
        </button>
      </form>
    </div>
  );
}
