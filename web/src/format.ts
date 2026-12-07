import type { FeedEvent, Repo, Session, Status } from "./types";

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

export const STATUS: Record<Status, { label: string; text: string; dot: string }> = {
  awaiting_approval: { label: "Needs approval", text: "text-attn", dot: "bg-attn border-attn" },
  awaiting_input: { label: "Needs input", text: "text-attn", dot: "bg-attn border-attn" },
  error: { label: "Error", text: "text-err", dot: "bg-err border-err" },
  working: { label: "Working", text: "text-work", dot: "bg-work border-work" },
  stale: { label: "No updates", text: "text-mute", dot: "border-mute" },
  idle: { label: "Idle", text: "text-mute", dot: "bg-idle border-idle" },
  ended: { label: "Ended", text: "text-faint", dot: "border-faint" },
};

const PRIORITY: Record<Status, number> = {
  awaiting_approval: 0,
  awaiting_input: 0,
  error: 1,
  working: 2,
  stale: 3,
  idle: 4,
  ended: 5,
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

export function changes(repo: Repo): string {
  if (repo.changed_files === 0) return "clean";
  return `${repo.changed_files} changed`;
}

export function aheadBehind(repo: Repo): string {
  const parts = [];
  if (repo.ahead) parts.push(`↑${repo.ahead}`);
  if (repo.behind) parts.push(`↓${repo.behind}`);
  return parts.join(" ");
}

const NOTIFICATION_TEXT: Record<string, string> = {
  idle_prompt: "Waiting for your input",
  elicitation_dialog: "Asking you a question",
  elicitation_url_dialog: "Waiting on a sign-in link",
  agent_needs_input: "Needs your input",
  permission_prompt: "Waiting for approval",
};

/** One line describing a feed event, in plain words. */
export function describe(e: FeedEvent): { text: string; code?: string; tone?: string } {
  const d = e.data as Record<string, string | number | boolean | undefined>;
  const tool = d.tool as string | undefined;
  switch (e.type) {
    case "session.started":
      return { text: d.source === "resume" ? "Resumed session" : "Started session" };
    case "session.ended":
      return { text: "Ended session" };
    case "prompt.submitted":
      return { text: d.title ? `Prompt sent: ${d.title}` : "Prompt sent" };
    case "tool.started":
      if (d.description) return { text: String(d.description), code: d.summary as string | undefined };
      return { text: tool ?? "Tool", code: d.summary as string | undefined };
    case "tool.failed":
      return { text: d.interrupted ? `${tool} interrupted` : `${tool} failed`, tone: "text-err" };
    case "attention.approval_needed":
      return { text: `Wants approval for ${tool ?? "a tool"}`, code: d.summary as string | undefined, tone: "text-attn" };
    case "attention.input_needed":
      return { text: NOTIFICATION_TEXT[String(d.kind)] ?? "Needs your input", tone: d.kind === "idle_prompt" ? undefined : "text-attn" };
    case "turn.completed":
      return { text: "Finished responding" };
    case "turn.failed":
      return { text: `Stopped with an error: ${d.error ?? "unknown"}`, tone: "text-err" };
    default:
      return { text: e.type };
  }
}
