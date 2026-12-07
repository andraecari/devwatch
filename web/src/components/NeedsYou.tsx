import { since } from "../format";
import type { Machine, Project, Session } from "../types";
import { Badge } from "./Badge";
import { toolLabel } from "./Sessions";
import { StatusLabel } from "./StatusDot";

interface Props {
  sessions: Session[];
  projects: Map<number, Project>;
  machines: Map<string, Machine>;
  now: number;
}

/** Sessions waiting on you, as slim one-line rows above the board. Hidden when there are none. */
export function NeedsYou({ sessions, projects, machines, now }: Props) {
  if (sessions.length === 0) return null;

  return (
    <section aria-label="Needs you" className="px-5 pt-4 lg:px-10 lg:pt-8">
      <ul className="flex flex-col gap-2">
        {sessions.map((s) => (
          <Alert
            key={s.id}
            session={s}
            project={s.project_id != null ? projects.get(s.project_id) : undefined}
            machine={machines.get(s.machine_id)}
            now={now}
          />
        ))}
      </ul>
    </section>
  );
}

function Alert({ session: s, project, machine, now }: {
  session: Session;
  project?: Project;
  machine?: Machine;
  now: number;
}) {
  const a = s.attention ?? {};
  const error = s.status === "error";
  const frame = error ? "bg-err/5 ring-err/40" : "bg-attn/5 ring-attn/40";
  const what = error
    ? { text: `Stopped: ${a.error ?? "unknown error"}` }
    : s.status === "awaiting_input"
      ? { text: "Waiting for your answer" }
      : { tool: a.tool, text: a.description ?? (a.tool ? undefined : "Waiting for your approval"), code: a.summary };

  return (
    <li className={`flex flex-wrap items-center gap-x-4 gap-y-1 rounded-md px-4 py-2 text-lg ring-1 ring-inset lg:flex-nowrap ${frame}`}>
      <StatusLabel session={s} />
      <span className="shrink-0 font-bold">{project?.name ?? "Unknown project"}</span>
      <Badge tone="idle">{machine?.name ?? s.machine_id}</Badge>
      <span className="order-2 min-w-0 basis-full truncate text-ink/90 lg:order-none lg:flex-1 lg:basis-auto">
        {what.tool && <Badge>{toolLabel(what.tool)}</Badge>} {what.text}
        {what.code && <span className="font-mono text-[0.9em] text-mute"> {what.code}</span>}
      </span>
      <span className={`tabular order-1 ml-auto shrink-0 lg:order-none lg:ml-0 ${error ? "text-err" : "text-attn"}`}>
        {error ? `${since(s.status_at, now)} ago` : `waiting ${since(s.status_at, now)}`}
      </span>
    </li>
  );
}
