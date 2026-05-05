"use client";

import Link from "next/link";
import { useEffect, useState, useTransition } from "react";

import { createRun, createSupervisor, listRuns, listSupervisors, type Run, type Supervisor } from "@/lib/api";
import { SectionCard } from "@/components/section-card";
import { StatusPill } from "@/components/status-pill";

const requiredActions = [
  "message_fulfillment_team",
  "message_payments_team",
  "message_logistics_team",
  "message_customer",
  "create_internal_note",
];

function formatDate(value: string | null) {
  if (!value) return "Not scheduled";
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

export function DashboardClient() {
  const [supervisors, setSupervisors] = useState<Supervisor[]>([]);
  const [runs, setRuns] = useState<Run[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [isPending, startTransition] = useTransition();

  const [templateName, setTemplateName] = useState("Delay Escalation Supervisor");
  const [baseInstruction, setBaseInstruction] = useState(
    "Prioritize quick detection of payment or logistics issues. Keep memory compact. Only message the customer when the event history justifies it.",
  );
  const [defaultWakeMinutes, setDefaultWakeMinutes] = useState("360");
  const [modelName, setModelName] = useState("");
  const [wakeAggressiveness, setWakeAggressiveness] = useState<"low" | "normal" | "high">("normal");

  const [selectedSupervisorId, setSelectedSupervisorId] = useState("");
  const [orderId, setOrderId] = useState("order-1001");
  const [customerName, setCustomerName] = useState("Aditi Rao");
  const [orderAmount, setOrderAmount] = useState("149.99");
  const [priorityNote, setPriorityNote] = useState("VIP customer, keep communication crisp.");
  const [initialInstructions, setInitialInstructions] = useState("If shipment is delayed, escalate immediately.");

  async function refreshData() {
    try {
      const [supervisorData, runData] = await Promise.all([listSupervisors(), listRuns()]);
      setSupervisors(supervisorData);
      setRuns(runData);
      if (!selectedSupervisorId && supervisorData[0]) {
        setSelectedSupervisorId(supervisorData[0].id);
      }
      setError(null);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Failed to load data");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void refreshData();
    const interval = window.setInterval(() => {
      void refreshData();
    }, 5000);
    return () => window.clearInterval(interval);
  }, [selectedSupervisorId]);

  const activeRuns = runs.filter((run) => ["starting", "running", "sleeping", "paused"].includes(run.status));
  const completedRuns = runs.filter((run) => !["starting", "running", "sleeping", "paused"].includes(run.status));

  return (
    <main className="mx-auto flex min-h-screen max-w-7xl flex-col gap-6 px-4 py-8 md:px-8">
      <section className="panel grain overflow-hidden rounded-[2rem] px-6 py-8 shadow-panel md:px-8">
        <div className="grid gap-8 lg:grid-cols-[1.25fr_0.75fr]">
          <div>
            <p className="mb-3 text-xs uppercase tracking-[0.32em] text-clay">Temporal + FastAPI + Next.js</p>
            <h1 className="max-w-3xl font-[var(--font-heading)] text-5xl tracking-tight text-ink md:text-6xl">
              WakeLine keeps each order under deliberate watch with memory, wakeups, and mock business actions.
            </h1>
            <p className="mt-5 max-w-2xl text-base leading-7 text-ink/75">
              Start one durable workflow per order, watch it sleep and wake over time, and inspect every event,
              instruction, and action from a single run detail page.
            </p>
          </div>
          <div className="grid gap-4 rounded-[1.5rem] border border-black/10 bg-white/70 p-5">
            <div>
              <p className="text-xs uppercase tracking-[0.28em] text-clay">Current footprint</p>
              <p className="mt-2 text-4xl font-semibold">{activeRuns.length}</p>
              <p className="text-sm text-ink/65">active runs</p>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-2xl bg-sand px-4 py-3">
                <p className="text-xs uppercase tracking-[0.18em] text-ink/60">Templates</p>
                <p className="mt-2 text-2xl font-semibold">{supervisors.length}</p>
              </div>
              <div className="rounded-2xl bg-pine/10 px-4 py-3">
                <p className="text-xs uppercase tracking-[0.18em] text-ink/60">Completed</p>
                <p className="mt-2 text-2xl font-semibold">{completedRuns.length}</p>
              </div>
            </div>
            {error ? <p className="rounded-2xl bg-rose-100 px-4 py-3 text-sm text-rose-700">{error}</p> : null}
          </div>
        </div>
      </section>

      <div className="grid gap-6 xl:grid-cols-[0.9fr_1.1fr]">
        <SectionCard title="Create Template" eyebrow="Supervisor setup">
          <form
            className="grid gap-4"
            onSubmit={(event) => {
              event.preventDefault();
              startTransition(() => {
                void createSupervisor({
                  name: templateName,
                  base_instruction: baseInstruction,
                  available_actions: requiredActions,
                  default_wake_minutes: Number(defaultWakeMinutes),
                  model_name: modelName || null,
                  wake_aggressiveness: wakeAggressiveness,
                })
                  .then(() => refreshData())
                  .catch((cause) => setError(cause instanceof Error ? cause.message : "Failed to create supervisor"));
              });
            }}
          >
            <input className="field" value={templateName} onChange={(event) => setTemplateName(event.target.value)} placeholder="Supervisor name" />
            <textarea
              className="field min-h-36"
              value={baseInstruction}
              onChange={(event) => setBaseInstruction(event.target.value)}
              placeholder="Base instruction"
            />
            <div className="grid gap-4 md:grid-cols-3">
              <input
                className="field"
                value={defaultWakeMinutes}
                onChange={(event) => setDefaultWakeMinutes(event.target.value)}
                placeholder="Default wake minutes"
              />
              <input className="field" value={modelName} onChange={(event) => setModelName(event.target.value)} placeholder="Model override (optional)" />
              <select className="field" value={wakeAggressiveness} onChange={(event) => setWakeAggressiveness(event.target.value as "low" | "normal" | "high")}>
                <option value="low">Low wake</option>
                <option value="normal">Normal wake</option>
                <option value="high">High wake</option>
              </select>
            </div>
            <p className="rounded-2xl bg-sand px-4 py-3 text-sm text-ink/70">
              Required actions stay fixed in the POC and are logged to the single activity timeline.
            </p>
            <button className="button-primary" disabled={isPending}>
              {isPending ? "Saving…" : "Save Supervisor Template"}
            </button>
          </form>
        </SectionCard>

        <SectionCard title="Start Run" eyebrow="Order entry">
          <form
            className="grid gap-4"
            onSubmit={(event) => {
              event.preventDefault();
              startTransition(() => {
                void createRun({
                  supervisor_id: selectedSupervisorId,
                  order_id: orderId,
                  order_context: {
                    customer_name: customerName,
                    amount_usd: Number(orderAmount),
                    priority_note: priorityNote,
                  },
                  initial_instructions: initialInstructions
                    .split("\n")
                    .map((item) => item.trim())
                    .filter(Boolean),
                })
                  .then((run) => {
                    window.location.href = `/runs/${run.id}`;
                  })
                  .catch((cause) => setError(cause instanceof Error ? cause.message : "Failed to create run"));
              });
            }}
          >
            <select className="field" value={selectedSupervisorId} onChange={(event) => setSelectedSupervisorId(event.target.value)}>
              <option value="">Select a supervisor template</option>
              {supervisors.map((supervisor) => (
                <option key={supervisor.id} value={supervisor.id}>
                  {supervisor.name}
                </option>
              ))}
            </select>
            <div className="grid gap-4 md:grid-cols-2">
              <input className="field" value={orderId} onChange={(event) => setOrderId(event.target.value)} placeholder="Order ID" />
              <input className="field" value={customerName} onChange={(event) => setCustomerName(event.target.value)} placeholder="Customer name" />
              <input className="field" value={orderAmount} onChange={(event) => setOrderAmount(event.target.value)} placeholder="Amount" />
              <input className="field" value={priorityNote} onChange={(event) => setPriorityNote(event.target.value)} placeholder="Priority note" />
            </div>
            <textarea
              className="field min-h-28"
              value={initialInstructions}
              onChange={(event) => setInitialInstructions(event.target.value)}
              placeholder="Per-run instructions, one per line"
            />
            <button className="button-primary" disabled={isPending || !selectedSupervisorId}>
              {isPending ? "Starting…" : "Start Order Run"}
            </button>
          </form>
        </SectionCard>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <SectionCard title="Active Runs" eyebrow="Monitoring">
          <div className="grid gap-4">
            {loading ? <p className="text-sm text-ink/60">Loading runs…</p> : null}
            {activeRuns.length === 0 ? <p className="text-sm text-ink/60">No active runs yet.</p> : null}
            {activeRuns.map((run) => (
              <Link
                key={run.id}
                href={`/runs/${run.id}`}
                className="rounded-[1.4rem] border border-black/10 bg-white/80 p-5 transition hover:-translate-y-0.5 hover:border-clay"
              >
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <p className="text-xs uppercase tracking-[0.24em] text-ink/50">{run.order_id}</p>
                    <h3 className="mt-2 text-xl font-semibold">{run.order_context.customer_name?.toString() || "Unnamed order"}</h3>
                  </div>
                  <StatusPill value={run.status} />
                </div>
                <p className="mt-4 text-sm leading-6 text-ink/70">{run.last_decision_summary}</p>
                <div className="mt-4 flex items-center justify-between text-sm text-ink/55">
                  <span>Order state: {run.order_state}</span>
                  <span>Next wake: {formatDate(run.next_wake_at)}</span>
                </div>
              </Link>
            ))}
          </div>
        </SectionCard>

        <SectionCard title="Completed Runs" eyebrow="History">
          <div className="grid gap-4">
            {completedRuns.length === 0 ? <p className="text-sm text-ink/60">Nothing completed yet.</p> : null}
            {completedRuns.map((run) => (
              <Link
                key={run.id}
                href={`/runs/${run.id}`}
                className="rounded-[1.4rem] border border-black/10 bg-white/80 p-5 transition hover:-translate-y-0.5 hover:border-pine"
              >
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <p className="text-xs uppercase tracking-[0.24em] text-ink/50">{run.order_id}</p>
                    <h3 className="mt-2 text-xl font-semibold">{run.final_summary || run.last_decision_summary}</h3>
                  </div>
                  <StatusPill value={run.status} />
                </div>
                <p className="mt-4 text-sm leading-6 text-ink/70">{run.final_learnings || "Final learnings will appear here."}</p>
                <div className="mt-4 text-sm text-ink/55">Completed: {formatDate(run.completed_at)}</div>
              </Link>
            ))}
          </div>
        </SectionCard>
      </div>
    </main>
  );
}
