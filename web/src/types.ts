// Mirrors read_state() in server/app/main.py.

export type Status =
  | "working"
  | "active"
  | "awaiting_approval"
  | "awaiting_input"
  | "idle"
  | "error"
  | "stale"
  | "ended";

export interface Machine {
  id: string;
  name: string;
  hostname: string | null;
  os: string | null;
  os_version: string | null;
  collector_version: string | null;
  last_seen_at: string | null;
  online: boolean;
}

export interface Repo {
  machine_id: string;
  worktree_path: string | null;
  captured_at: string;
  branch: string | null;
  detached: boolean;
  ahead?: number | null;
  behind?: number | null;
  staged: number;
  unstaged: number;
  untracked: number;
  changed_files: number;
  last_commit?: { sha: string; subject: string; at: string } | null;
  is_worktree: boolean;
}

export interface Project {
  id: number;
  key: string;
  name: string;
  first_seen_at: string;
  last_activity_at: string;
  repos: Repo[];
}

export interface Activity {
  tool?: string;
  summary?: string;
  description?: string;
}

export interface Subagent {
  agent_id: string;
  agent_type: string;
  /** What the main session asked it to do (the Agent tool's description). */
  label: string;
  status: "running" | "done";
  activity: Activity | null;
  status_at: string;
}

export interface Session {
  id: number;
  provider: string;
  provider_session_id: string;
  machine_id: string;
  project_id: number | null;
  cwd: string | null;
  worktree_path: string | null;
  title: string | null;
  model: string | null;
  status: Status;
  status_source: "confirmed" | "inferred";
  /** Why a session is shown as stale: its machine stopped checking in, or it went silent mid-work. */
  stale_reason: "offline" | "silent" | null;
  status_at: string;
  activity: Activity | null;
  activity_at: string | null;
  attention: (Activity & { kind?: string; error?: string }) | null;
  started_at: string;
  ended_at: string | null;
  end_reason: string | null;
  last_event_at: string;
  /** Hidden from the board by hand. Only idle sessions can be; the next status change undoes it. */
  hidden: boolean;
  subagents: Subagent[];
}

export interface FeedEvent {
  event_id: string;
  type: string;
  machine_id: string;
  occurred_at: string;
  data: Record<string, unknown>;
  project_name: string | null;
  /** Set when a subagent did this, with its type and job if known. */
  agent_id: string | null;
  agent_type: string | null;
  agent_label: string | null;
}

export interface State {
  now: string;
  machines: Machine[];
  projects: Project[];
  sessions: Session[];
  events: FeedEvent[];
}
