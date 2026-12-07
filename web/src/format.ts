import type { FeedEvent, Session, Status } from "./types";

export function since(iso: string | null | undefined, now: number): string {
  if (!iso) return "";
  const seconds = Math.max(0, (now - Date.parse(iso)) / 1000);
  if (seconds < 45) return "now";
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes}m`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return minutes % 60 ? `${hours}h ${minutes % 60}m` : `${hours}h`;
  return `${Math.floor(hours / 24)}d`;
}

export function clockTime(iso: string, seconds = false): string {
  return new Date(iso).toLocaleTimeString([], {
    hour: "numeric",
    minute: "2-digit",
    ...(seconds ? { second: "2-digit" } : {}),
  });
}

export const STATUS: Record<Status, { label: string; text: string; dot: string; pill: string }> = {
  awaiting_approval: { label: "Needs approval", text: "text-attn", dot: "bg-attn border-attn", pill: "bg-attn/15" },
  awaiting_input: { label: "Needs input", text: "text-attn", dot: "bg-attn border-attn", pill: "bg-attn/15" },
  error: { label: "Error", text: "text-err", dot: "bg-err border-err", pill: "bg-err/15" },
  working: { label: "Working", text: "text-work", dot: "bg-work border-work", pill: "bg-work/15" },
  active: { label: "Active", text: "text-active", dot: "bg-active border-active", pill: "bg-active/15" },
  stale: { label: "No updates", text: "text-mute", dot: "border-mute", pill: "" },
  idle: { label: "Idle", text: "text-mute", dot: "bg-idle border-idle", pill: "bg-idle/20" },
  ended: { label: "Ended", text: "text-faint", dot: "border-faint", pill: "" },
};

const PRIORITY: Record<Status, number> = {
  awaiting_approval: 0,
  awaiting_input: 0,
  error: 1,
  working: 2,
  active: 3,
  stale: 4,
  idle: 5,
  ended: 6,
};

export function bySessionPriority(a: Session, b: Session): number {
  return PRIORITY[a.status] - PRIORITY[b.status] || b.last_event_at.localeCompare(a.last_event_at);
}

export function needsYou(s: Session): boolean {
  return s.status === "awaiting_approval" || s.status === "awaiting_input" || s.status === "error";
}

export function basename(path: string | null | undefined): string {
  if (!path) return "";
  const parts = path.split(/[\\/]/).filter(Boolean);
  return parts[parts.length - 1] ?? path;
}

const NOTIFICATION_TEXT: Record<string, string> = {
  idle_prompt: "Waiting for your input",
  elicitation_dialog: "Asking you a question",
  elicitation_url_dialog: "Waiting on a sign-in link",
  agent_needs_input: "Needs your input",
  permission_prompt: "Waiting for approval",
};

type BadgeTone = "neutral" | "work" | "active" | "attn" | "err" | "ok" | "idle";

/** A feed event as a type label plus a short line. */
export function describe(e: FeedEvent): { badge: string; tone: BadgeTone; text?: string; code?: string } {
  const d = e.data as Record<string, string | number | boolean | undefined>;
  const tool = d.tool as string | undefined;
  const summary = d.summary as string | undefined;
  const short = (t?: string) => (t?.startsWith("mcp__") ? t.split("__")[1] : t);
  switch (e.type) {
    case "session.started":
      return { badge: "Session", tone: "idle", text: d.source === "resume" ? "Resumed" : "Started" };
    case "session.ended":
      return { badge: "Session", tone: "idle", text: "Ended" };
    case "prompt.submitted":
      return { badge: "Prompt", tone: "work", text: d.title ? String(d.title) : undefined };
    case "tool.started":
      return d.description
        ? { badge: short(tool) ?? "Tool", tone: "neutral", text: String(d.description), code: summary }
        : { badge: short(tool) ?? "Tool", tone: "neutral", code: summary };
    case "tool.failed":
      return { badge: short(tool) ?? "Tool", tone: "err", text: d.interrupted ? "Interrupted" : "Failed" };
    case "attention.approval_needed":
      return { badge: "Approval", tone: "attn", text: tool ? `Wants to run ${short(tool)}` : undefined, code: summary };
    case "attention.input_needed":
      return d.kind === "idle_prompt"
        ? { badge: "Waiting", tone: "idle", text: "Your turn" }
        : { badge: "Input", tone: "attn", text: NOTIFICATION_TEXT[String(d.kind)] ?? "Needs your input" };
    case "turn.completed":
      return { badge: "Done", tone: "active", text: "Finished responding" };
    case "turn.failed":
      return { badge: "Error", tone: "err", text: String(d.error ?? "unknown") };
    case "subagent.started":
      return { badge: "Subagent", tone: "work", text: e.agent_label ?? `${d.agent_type ?? "subagent"} started` };
    case "subagent.finished":
      return { badge: "Subagent", tone: "idle", text: `Finished: ${e.agent_label ?? d.agent_type ?? "subagent"}` };
    default:
      return { badge: e.type, tone: "neutral" };
  }
}
