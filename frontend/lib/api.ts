export type WakeAggressiveness = "low" | "normal" | "high";

export type Supervisor = {
  id: string;
  name: string;
  base_instruction: string;
  available_actions: string[];
  default_wake_minutes: number;
  model_name: string | null;
  wake_aggressiveness: WakeAggressiveness;
  created_at: string;
  updated_at: string;
};

export type Run = {
  id: string;
  order_id: string;
  supervisor_id: string;
  temporal_workflow_id: string;
  temporal_run_id: string | null;
  status: string;
  order_state: string;
  order_context: Record<string, unknown>;
  memory_summary: string;
  last_decision_summary: string;
  next_wake_at: string | null;
  paused_at: string | null;
  extra_instructions: string[];
  final_summary: string | null;
  final_learnings: string | null;
  final_recommendations: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
};

export type ActivityEntry = {
  id: number;
  run_id: string;
  entry_type: string;
  subtype: string;
  summary: string;
  payload: Record<string, unknown>;
  created_at: string;
};

export type RunDetail = {
  run: Run;
  activities: ActivityEntry[];
};

type FetchInit = Omit<RequestInit, "body"> & {
  body?: unknown;
};

const apiBaseUrl = "/backend-api";

export const eventOptions = [
  "order_created",
  "payment_confirmed",
  "payment_failed",
  "shipment_created",
  "shipment_delayed",
  "delivered",
  "refund_requested",
  "customer_message_received",
  "no_update_for_n_hours",
];

async function request<T>(path: string, init?: FetchInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${apiBaseUrl}${path}`, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...(init?.headers ?? {}),
      },
      body: init?.body ? JSON.stringify(init.body) : undefined,
      cache: "no-store",
    });
  } catch (cause) {
    if (cause instanceof TypeError) {
      throw new Error(
        "Could not reach the backend proxy. Restart the frontend dev server, then verify the backend health endpoint at http://127.0.0.1:8001/health.",
      );
    }
    throw cause;
  }
  if (!response.ok) {
    const message = await response.text();
    throw new Error(message || `Request failed with status ${response.status}`);
  }
  return response.json() as Promise<T>;
}

export function listSupervisors() {
  return request<Supervisor[]>("/supervisors");
}

export function createSupervisor(body: {
  name: string;
  base_instruction: string;
  available_actions: string[];
  default_wake_minutes: number;
  model_name: string | null;
  wake_aggressiveness: WakeAggressiveness;
}) {
  return request<Supervisor>("/supervisors", { method: "POST", body });
}

export function listRuns() {
  return request<Run[]>("/runs");
}

export function createRun(body: {
  supervisor_id: string;
  order_id: string;
  order_context: Record<string, unknown>;
  initial_instructions: string[];
}) {
  return request<Run>("/runs", { method: "POST", body });
}

export function getRun(runId: string) {
  return request<RunDetail>(`/runs/${runId}`);
}

export function postRunEvent(
  runId: string,
  body: { event_type: string; summary: string; payload: Record<string, unknown> },
) {
  return request<{ accepted: boolean; message: string }>(`/runs/${runId}/events`, {
    method: "POST",
    body,
  });
}

export function postInstruction(runId: string, body: { instruction: string }) {
  return request<{ accepted: boolean; message: string }>(`/runs/${runId}/instructions`, {
    method: "POST",
    body,
  });
}

export function postCommand(runId: string, command: "interrupt" | "pause" | "resume" | "terminate", reason?: string) {
  return request<{ accepted: boolean; message: string }>(`/runs/${runId}/${command}`, {
    method: "POST",
    body: { reason: reason || null },
  });
}
