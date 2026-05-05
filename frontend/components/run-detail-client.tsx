"use client";

import Link from "next/link";
import { useEffect, useState, useTransition } from "react";

import { eventOptions, getRun, postCommand, postInstruction, postRunEvent, type ActivityEntry, type RunDetail } from "@/lib/api";
import { SectionCard } from "@/components/section-card";
import { StatusPill } from "@/components/status-pill";

function formatDate(value: string | null) {
  if (!value) return "Not scheduled";
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

function formatDateTimeVerbose(value: string) {
  return new Intl.DateTimeFormat(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZoneName: "short",
  }).format(new Date(value));
}

function looksLikeIsoDate(value: string) {
  return !Number.isNaN(Date.parse(value)) && /[tT]/.test(value);
}

function formatPayloadValue(value: unknown): string {
  if (typeof value === "string") {
    return looksLikeIsoDate(value) ? formatDateTimeVerbose(value) : value;
  }
  if (typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }
  if (value === null) {
    return "None";
  }
  return JSON.stringify(value, null, 2);
}

function renderPayload(payload: Record<string, unknown>) {
  return (
    <dl className="mt-3 grid gap-3 rounded-2xl bg-black/5 p-3 text-sm text-ink/70">
      {Object.entries(payload).map(([key, value]) => (
        <div key={key} className="grid gap-1 border-b border-black/5 pb-3 last:border-b-0 last:pb-0">
          <dt className="text-[11px] uppercase tracking-[0.18em] text-ink/45">{key.replaceAll("_", " ")}</dt>
          {typeof value === "object" && value !== null && !Array.isArray(value) ? (
            <dd className="overflow-x-auto whitespace-pre-wrap rounded-xl bg-white/60 p-3 font-[var(--font-mono)] text-xs">
              {JSON.stringify(value, null, 2)}
            </dd>
          ) : (
            <dd className="leading-6">{formatPayloadValue(value)}</dd>
          )}
        </div>
      ))}
    </dl>
  );
}

function entryTone(entry: ActivityEntry) {
  if (entry.entry_type === "action") return "border-clay/20 bg-clay/5";
  if (entry.entry_type === "final_output") return "border-emerald-200 bg-emerald-50";
  if (entry.entry_type === "instruction") return "border-indigo-200 bg-indigo-50";
  return "border-black/10 bg-white/75";
}

export function RunDetailClient({ runId }: { runId: string }) {
  const [detail, setDetail] = useState<RunDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [isPending, startTransition] = useTransition();

  const [eventType, setEventType] = useState("payment_confirmed");
  const [eventSummary, setEventSummary] = useState("Payment completed successfully.");
  const [eventPayload, setEventPayload] = useState("{\n  \"source\": \"simulator\"\n}");
  const [instruction, setInstruction] = useState("For this order, prioritize speed over cost.");
  const [commandReason, setCommandReason] = useState("");

  async function refreshDetail() {
    try {
      const next = await getRun(runId);
      setDetail(next);
      setError(null);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Failed to load run");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void refreshDetail();
    const interval = window.setInterval(() => {
      void refreshDetail();
    }, 4000);
    return () => window.clearInterval(interval);
  }, [runId]);

  function parsePayload() {
    try {
      return JSON.parse(eventPayload) as Record<string, unknown>;
    } catch {
      throw new Error("Event payload must be valid JSON");
    }
  }

  const run = detail?.run;

  return (
    <main className="mx-auto flex min-h-screen max-w-7xl flex-col gap-6 px-4 py-8 md:px-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Link href="/" className="text-sm uppercase tracking-[0.28em] text-clay">
            Back to dashboard
          </Link>
          <h1 className="mt-3 font-[var(--font-heading)] text-5xl tracking-tight">{run?.order_id ?? "Loading run…"}</h1>
          <p className="mt-3 max-w-3xl text-base leading-7 text-ink/70">
            Inspect the compact memory, live timeline, and event-driven wake or sleep behavior for a single order workflow.
          </p>
        </div>
        {run ? <StatusPill value={run.status} /> : null}
      </div>

      {error ? <p className="rounded-2xl bg-rose-100 px-4 py-3 text-sm text-rose-700">{error}</p> : null}
      {loading && !detail ? <p className="text-sm text-ink/60">Loading run detail…</p> : null}

      {run ? (
        <>
          <div className="grid gap-6 xl:grid-cols-[0.9fr_1.1fr]">
            <SectionCard title="Run Snapshot" eyebrow="Workflow state">
              <div className="grid gap-4 text-sm text-ink/75">
                <div className="grid gap-4 md:grid-cols-2">
                  <div className="rounded-[1.4rem] bg-white/75 p-4">
                    <p className="text-xs uppercase tracking-[0.22em] text-ink/50">Order state</p>
                    <p className="mt-2 text-xl font-semibold text-ink">{run.order_state}</p>
                  </div>
                  <div className="rounded-[1.4rem] bg-white/75 p-4">
                    <p className="text-xs uppercase tracking-[0.22em] text-ink/50">Next wake</p>
                    <p className="mt-2 text-xl font-semibold text-ink">{formatDate(run.next_wake_at)}</p>
                  </div>
                </div>
                <div className="rounded-[1.4rem] bg-white/75 p-4">
                  <p className="text-xs uppercase tracking-[0.22em] text-ink/50">Last decision</p>
                  <p className="mt-2 leading-7">{run.last_decision_summary}</p>
                </div>
                <div className="rounded-[1.4rem] bg-white/75 p-4">
                  <p className="text-xs uppercase tracking-[0.22em] text-ink/50">Compact memory</p>
                  <p className="mt-2 whitespace-pre-wrap leading-7">{run.memory_summary || "Memory summary will appear after the first agent turn."}</p>
                </div>
                <div className="rounded-[1.4rem] bg-white/75 p-4">
                  <p className="text-xs uppercase tracking-[0.22em] text-ink/50">Run-specific instructions</p>
                  <div className="mt-3 flex flex-wrap gap-2">
                    {run.extra_instructions.length === 0 ? <span className="text-ink/55">No extra instructions yet.</span> : null}
                    {run.extra_instructions.map((item, index) => (
                      <span key={`${item}-${index}`} className="rounded-full bg-sand px-3 py-2 text-xs text-ink/75">
                        {item}
                      </span>
                    ))}
                  </div>
                </div>
              </div>
            </SectionCard>

            <SectionCard title="Control Panel" eyebrow="Signals and commands">
              <div className="grid gap-6">
                <form
                  className="grid gap-4 rounded-[1.4rem] border border-black/10 bg-white/70 p-4"
                  onSubmit={(event) => {
                    event.preventDefault();
                    startTransition(() => {
                      void postRunEvent(runId, {
                        event_type: eventType,
                        summary: eventSummary,
                        payload: parsePayload(),
                      })
                        .then(() => refreshDetail())
                        .catch((cause) => setError(cause instanceof Error ? cause.message : "Failed to send event"));
                    });
                  }}
                >
                  <div className="grid gap-4 md:grid-cols-2">
                    <select className="field" value={eventType} onChange={(event) => setEventType(event.target.value)}>
                      {eventOptions.map((option) => (
                        <option key={option} value={option}>
                          {option}
                        </option>
                      ))}
                    </select>
                    <input className="field" value={eventSummary} onChange={(event) => setEventSummary(event.target.value)} placeholder="Event summary" />
                  </div>
                  <textarea className="field min-h-28 font-[var(--font-mono)] text-xs" value={eventPayload} onChange={(event) => setEventPayload(event.target.value)} />
                  <button className="button-primary" disabled={isPending}>
                    Inject Event
                  </button>
                </form>

                <form
                  className="grid gap-4 rounded-[1.4rem] border border-black/10 bg-white/70 p-4"
                  onSubmit={(event) => {
                    event.preventDefault();
                    startTransition(() => {
                      void postInstruction(runId, { instruction })
                        .then(() => refreshDetail())
                        .catch((cause) => setError(cause instanceof Error ? cause.message : "Failed to add instruction"));
                    });
                  }}
                >
                  <textarea className="field min-h-24" value={instruction} onChange={(event) => setInstruction(event.target.value)} />
                  <button className="button-secondary" disabled={isPending}>
                    Add Instruction
                  </button>
                </form>

                <div className="grid gap-3 rounded-[1.4rem] border border-black/10 bg-white/70 p-4">
                  <input className="field" value={commandReason} onChange={(event) => setCommandReason(event.target.value)} placeholder="Optional reason for pause, resume, interrupt, or terminate" />
                  <div className="grid gap-3 md:grid-cols-4">
                    {(["interrupt", "pause", "resume", "terminate"] as const).map((command) => (
                      <button
                        key={command}
                        className={command === "terminate" ? "button-primary bg-rose-600 hover:bg-rose-700" : "button-secondary"}
                        disabled={isPending}
                        onClick={(event) => {
                          event.preventDefault();
                          startTransition(() => {
                            void postCommand(runId, command, commandReason)
                              .then(() => refreshDetail())
                              .catch((cause) => setError(cause instanceof Error ? cause.message : `Failed to ${command} run`));
                          });
                        }}
                      >
                        {command}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            </SectionCard>
          </div>

          <div className="grid gap-6 lg:grid-cols-[1.2fr_0.8fr]">
            <SectionCard title="Timeline" eyebrow="Activity log">
              <div className="grid gap-3">
                {detail.activities.map((entry) => (
                  <article key={entry.id} className={`rounded-[1.4rem] border p-4 ${entryTone(entry)}`}>
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <p className="text-xs uppercase tracking-[0.22em] text-ink/45">
                          {entry.entry_type} / {entry.subtype}
                        </p>
                        <p className="mt-2 text-base font-medium text-ink">{entry.summary}</p>
                      </div>
                      <p className="text-xs text-ink/50">{formatDate(entry.created_at)}</p>
                    </div>
                    {Object.keys(entry.payload).length > 0 ? renderPayload(entry.payload) : null}
                  </article>
                ))}
              </div>
            </SectionCard>

            <SectionCard title="Final Output" eyebrow="Completion">
              <div className="grid gap-4 text-sm leading-7 text-ink/75">
                <div className="rounded-[1.4rem] bg-white/75 p-4">
                  <p className="text-xs uppercase tracking-[0.22em] text-ink/50">Summary</p>
                  <p className="mt-2">{run.final_summary || "Workflow is still active."}</p>
                </div>
                <div className="rounded-[1.4rem] bg-white/75 p-4">
                  <p className="text-xs uppercase tracking-[0.22em] text-ink/50">Learnings</p>
                  <p className="mt-2">{run.final_learnings || "Learnings will be generated when the workflow completes."}</p>
                </div>
                <div className="rounded-[1.4rem] bg-white/75 p-4">
                  <p className="text-xs uppercase tracking-[0.22em] text-ink/50">Recommendations</p>
                  <p className="mt-2">{run.final_recommendations || "Recommendations will appear after completion."}</p>
                </div>
              </div>
            </SectionCard>
          </div>
        </>
      ) : null}
    </main>
  );
}
