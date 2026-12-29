"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { Database, Loader2, Plus, RotateCcw, Send, Sparkles } from "lucide-react";
import { ApiError, api } from "@/lib/api";
import { formatCount, formatDate } from "@/lib/format";
import type {
  AnalystAnswer,
  ChatMessage,
  Conversation,
  DataSource,
} from "@/lib/types";
import { AnalystChartView } from "@/components/charts";
import { AppShell } from "@/components/shell";
import {
  Card,
  FormError,
  Spinner,
  inputClass,
  labelClass,
  primaryButtonClass,
  secondaryButtonClass,
} from "@/components/ui";

const EXAMPLES = [
  "How much revenue did we generate this month?",
  "Which products did not sell this month?",
  "Why did revenue decrease?",
  "Which products are low stock?",
  "What should I reorder next month?",
  "How can I increase sales?",
  "Forecast revenue for the next 3 months.",
  "Generate a revenue report.",
];

const HEADINGS = [
  "Verified findings",
  "Observed patterns",
  "Possible reasons (hypotheses, not confirmed facts)",
  "Suggested next steps",
  "Facts",
  "Patterns",
  "Suggestions",
];

function engineLabel(engine?: string): string {
  if (engine === "llm_assistant") {
    return "Assistant chat is on. Answers use only numbers counted from your file.";
  }
  if (engine === "llm") {
    return "The model read your question. Python counted every number.";
  }
  return "Built-in rules answered this. Add an LLM key in .env to chat freely.";
}

function AnswerText({ text }: { text: string }) {
  return (
    <div className="space-y-2 text-[15px] leading-relaxed text-[var(--text)]">
      {text.split("\n").map((line, index) => {
        if (!line.trim()) return null;
        const clean = line.trim().replace(/^#{1,6}\s+/, "");
        const heading = clean.replace(/\*\*/g, "").replace(/:$/, "");
        if (HEADINGS.includes(heading)) {
          return (
            <p key={index} className="pt-2 font-semibold first:pt-0">
              {heading}
            </p>
          );
        }
        return (
          <p key={index} className="whitespace-pre-wrap break-words">
            {line.replace(/\*\*/g, "")}
          </p>
        );
      })}
    </div>
  );
}

function AssistantCard({ message }: { message: ChatMessage }) {
  const ctx = message.calculation_context;
  return (
    <article className="min-w-0 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-5 shadow-[var(--shadow)]">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <span className="inline-flex items-center gap-1.5 rounded-full bg-[var(--secondary-soft)] px-3 py-1 text-xs font-semibold text-[var(--secondary-strong)]">
          <Sparkles size={13} aria-hidden /> AI analyst assistant
        </span>
        <span className="text-xs text-[var(--muted)]">
          {engineLabel(message.engine)}
        </span>
      </div>
      <AnswerText text={message.content} />
      {message.chart && (
        <div className="mt-4">
          <AnalystChartView chart={message.chart} />
        </div>
      )}
      {message.table && message.table.rows.length > 0 && (
        <div className="mt-4 max-w-full overflow-x-auto rounded-xl border border-[var(--border)]">
          <table className="w-full min-w-[420px] text-left text-sm">
            <thead>
              <tr className="bg-[var(--surface-muted)]">
                {message.table.columns.map((column) => (
                  <th
                    key={column}
                    className="px-4 py-2.5 font-semibold text-[var(--text)]"
                  >
                    {column}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {message.table.rows.map((row, rowIndex) => (
                <tr
                  key={rowIndex}
                  className="border-t border-[var(--border)]"
                >
                  {row.map((cell, cellIndex) => (
                    <td
                      key={cellIndex}
                      className="px-4 py-2.5 text-[var(--text)]"
                    >
                      {typeof cell === "number"
                        ? formatCount(cell)
                        : cell}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {ctx && (
        <details className="mt-4 rounded-xl border border-[var(--border)] bg-[var(--surface-muted)] px-4 py-3">
          <summary className="cursor-pointer text-sm font-semibold text-[var(--text)] focus-visible:outline-2 focus-visible:outline-[var(--accent)]">
            How this was calculated
          </summary>
          <dl className="mt-3 space-y-1.5 text-sm text-[var(--muted)]">
            <div>
              Rows counted: {formatCount(ctx.rows_counted)} of{" "}
              {formatCount(ctx.rows_total)} in the selected period (
              {formatCount(ctx.rows_in_source)} in the source)
            </div>
            {Object.keys(ctx.statuses_excluded).length > 0 && (
              <div>
                Excluded by status:{" "}
                {Object.entries(ctx.statuses_excluded)
                  .map(([status, count]) => `${status} (${count})`)
                  .join(", ")}
              </div>
            )}
            <div>
              Columns used:{" "}
              {Object.entries(ctx.columns_used)
                .map(([role, column]) => `${role} = ${column}`)
                .join(", ") || "none"}
            </div>
            {(ctx.date_range_applied.date_from ||
              ctx.date_range_applied.date_to) && (
              <div>
                Period: {ctx.date_range_applied.date_from || "start"} to{" "}
                {ctx.date_range_applied.date_to || "end"}
                {ctx.anchor_date
                  ? ` (latest date in data: ${ctx.anchor_date})`
                  : ""}
              </div>
            )}
            {ctx.category_applied && (
              <div>Category filter: {ctx.category_applied}</div>
            )}
            {ctx.notes.map((note) => (
              <div key={note}>{note}</div>
            ))}
          </dl>
        </details>
      )}
    </article>
  );
}

export default function AiAnalystPage() {
  const [sources, setSources] = useState<DataSource[] | null>(null);
  const [sourceId, setSourceId] = useState("");
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [question, setQuestion] = useState("");
  const [pending, setPending] = useState(false);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastQuestion, setLastQuestion] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  const loadConversations = useCallback(async () => {
    try {
      const data = await api<Conversation[]>("/api/conversations");
      setConversations(data);
    } catch {
      // History is secondary; asking questions still works.
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const data = await api<DataSource[]>("/api/data-sources");
        if (cancelled) return;
        setSources(data);
        if (data.length > 0) setSourceId(data[0].id);
      } catch (err) {
        if (!cancelled) {
          setSources([]);
          setError(
            err instanceof ApiError
              ? err.message
              : "We could not load your data sources.",
          );
        }
      }
      if (!cancelled) loadConversations();
    })();
    return () => {
      cancelled = true;
    };
  }, [loadConversations]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, pending]);

  async function ask(text: string) {
    const trimmed = text.trim();
    if (!trimmed || !sourceId || pending) return;
    setError(null);
    setLastQuestion(trimmed);
    setPending(true);
    const optimistic: ChatMessage = {
      id: `local-${Date.now()}`,
      role: "user",
      content: trimmed,
      created_at: null,
    };
    setMessages((current) => [...current, optimistic]);
    setQuestion("");
    try {
      const data = await api<AnalystAnswer>("/api/analytics/query", {
        method: "POST",
        body: JSON.stringify({
          source_id: sourceId,
          question: trimmed,
          conversation_id: conversationId,
        }),
      });
      setConversationId(data.conversation_id);
      setMessages((current) => [
        ...current,
        {
          id: data.message_id,
          role: "assistant",
          content: data.answer,
          created_at: null,
          intent: data.intent,
          chart: data.chart,
          table: data.table,
          calculation_context: data.calculation_context,
          engine: data.engine,
        },
      ]);
      loadConversations();
    } catch (err) {
      setMessages((current) =>
        current.filter((message) => message.id !== optimistic.id),
      );
      setError(
        err instanceof ApiError
          ? err.message
          : "No answer came back. Ask again, or reword the question.",
      );
    } finally {
      setPending(false);
    }
  }

  async function openConversation(conversation: Conversation) {
    setLoadingHistory(true);
    setError(null);
    try {
      const data = await api<{
        conversation: Conversation;
        messages: ChatMessage[];
      }>(`/api/conversations/${conversation.id}/messages`);
      setConversationId(conversation.id);
      setSourceId(conversation.source_id);
      setMessages(data.messages);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "We could not open that conversation.",
      );
    } finally {
      setLoadingHistory(false);
    }
  }

  function newConversation() {
    setConversationId(null);
    setMessages([]);
    setError(null);
    setLastQuestion(null);
  }

  return (
    <AppShell
      title="AI analyst"
      subtitle="Ask about your data in plain words. Follow-ups work too, and every number is counted from your rows."
    >
      {sources === null ? (
        <Spinner label="Loading your data sources…" />
      ) : sources.length === 0 ? (
        <Card>
          <div className="py-8 text-center">
            <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-[var(--accent-soft)] text-[var(--accent-strong)]">
              <Database size={22} aria-hidden />
            </span>
            <h2 className="mt-4 text-lg font-semibold text-[var(--text)]">
              Add data first
            </h2>
            <p className="mx-auto mt-2 max-w-md text-[15px] leading-relaxed text-[var(--muted)]">
              The analyst answers only from your own uploaded data, so
              there is nothing to ask about yet. Upload a CSV or Excel
              file to get started.
            </p>
            <Link href="/data-sources" className={`${primaryButtonClass} mt-5`}>
              Add a data source
            </Link>
          </div>
        </Card>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-[280px_minmax(0,1fr)]">
          <aside className="min-w-0 space-y-4">
            <Card title="Data source">
              <label htmlFor="analyst-source" className={labelClass}>
                Answer from
              </label>
              <select
                id="analyst-source"
                className={inputClass}
                value={sourceId}
                onChange={(event) => {
                  setSourceId(event.target.value);
                  newConversation();
                }}
              >
                {sources.map((source) => (
                  <option key={source.id} value={source.id}>
                    {source.name} ({formatCount(source.row_count)} rows)
                  </option>
                ))}
              </select>
              <p className="mt-3 text-sm leading-relaxed text-[var(--muted)]">
                {messages.some((m) => m.role === "assistant")
                  ? `${engineLabel(
                      messages.find((m) => m.role === "assistant")?.engine,
                    )}.`
                  : "Answers come only from this source. The engine used is shown on every answer."}
              </p>
            </Card>
            <Card
              title="Conversations"
              action={
                <button
                  type="button"
                  onClick={newConversation}
                  className="inline-flex items-center gap-1 text-sm font-semibold text-[var(--accent-strong)] focus-visible:outline-2 focus-visible:outline-[var(--accent)]"
                >
                  <Plus size={15} aria-hidden /> New
                </button>
              }
            >
              {conversations.length === 0 ? (
                <p className="text-sm text-[var(--muted)]">
                  No conversations yet. Ask your first question.
                </p>
              ) : (
                <ul className="space-y-1">
                  {conversations.map((conversation) => (
                    <li key={conversation.id}>
                      <button
                        type="button"
                        onClick={() => openConversation(conversation)}
                        aria-current={
                          conversation.id === conversationId
                            ? "true"
                            : undefined
                        }
                        className={`w-full rounded-lg px-3 py-2 text-left transition focus-visible:outline-2 focus-visible:outline-[var(--accent)] ${
                          conversation.id === conversationId
                            ? "bg-[var(--accent-soft)]"
                            : "hover:bg-[var(--surface-muted)]"
                        }`}
                      >
                        <span className="block truncate text-sm font-medium text-[var(--text)]">
                          {conversation.title}
                        </span>
                        <span className="block text-xs text-[var(--muted)]">
                          {formatDate(conversation.updated_at)}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          </aside>

          <section className="min-w-0 space-y-4">
            {loadingHistory ? (
              <Spinner label="Opening conversation…" />
            ) : messages.length === 0 ? (
              <Card>
                <h2 className="text-base font-semibold text-[var(--text)]">
                  Ask anything about this data source
                </h2>
                <p className="mt-1 text-sm leading-relaxed text-[var(--muted)]">
                  Revenue, products, customers, slow sellers, next
                  steps — start with an example, or write your own
                  question below and keep the conversation going.
                </p>
                <div className="mt-4 flex flex-wrap gap-2">
                  {EXAMPLES.map((example) => (
                    <button
                      key={example}
                      type="button"
                      disabled={pending}
                      onClick={() => ask(example)}
                      className="rounded-full border border-[var(--border)] bg-[var(--surface)] px-3.5 py-2 text-left text-sm font-medium text-[var(--text)] transition hover:bg-[var(--surface-muted)] focus-visible:outline-2 focus-visible:outline-[var(--accent)] disabled:opacity-60"
                    >
                      {example}
                    </button>
                  ))}
                </div>
              </Card>
            ) : (
              messages.map((message) =>
                message.role === "user" ? (
                  <div key={message.id} className="flex justify-end">
                    <p className="max-w-[85%] whitespace-pre-wrap break-words rounded-2xl bg-[var(--accent)] px-4 py-3 text-[15px] leading-relaxed text-[var(--on-accent)]">
                      {message.content}
                    </p>
                  </div>
                ) : (
                  <AssistantCard key={message.id} message={message} />
                ),
              )
            )}

            {pending && (
              <div
                role="status"
                className="flex items-center gap-3 rounded-2xl border border-[var(--border)] bg-[var(--surface)] px-5 py-4 text-[15px] text-[var(--muted)]"
              >
                <Loader2 size={18} className="animate-spin" aria-hidden />
                Thinking with your data…
              </div>
            )}

            <FormError message={error} />
            {error && lastQuestion && !pending && (
              <button
                type="button"
                onClick={() => ask(lastQuestion)}
                className={secondaryButtonClass}
              >
                <RotateCcw size={16} aria-hidden /> Try that question again
              </button>
            )}

            <form
              className="flex flex-col gap-3 sm:flex-row"
              onSubmit={(event) => {
                event.preventDefault();
                ask(question);
              }}
            >
              <label htmlFor="analyst-question" className="sr-only">
                Your question
              </label>
              <input
                id="analyst-question"
                className={inputClass}
                value={question}
                maxLength={500}
                onChange={(event) => setQuestion(event.target.value)}
                placeholder="Ask anything about this file or your business…"
                disabled={pending}
              />
              <button
                type="submit"
                disabled={pending || question.trim().length < 3}
                className={primaryButtonClass}
              >
                <Send size={16} aria-hidden /> Ask
              </button>
            </form>
            <div ref={bottomRef} />
          </section>
        </div>
      )}
    </AppShell>
  );
}
