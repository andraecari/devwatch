import { since } from "../format";
import type { Machine, Project, Session } from "../types";

interface Props {
  sessions: Session[];
  projects: Map<number, Project>;
  machines: Map<string, Machine>;
  now: number;
}

function ask(s: Session): { text: string; code?: string } {
  const a = s.attention ?? {};
  if (s.status === "error") return { text: `stopped with an error: ${a.error ?? "unknown"}` };
  if (s.status === "awaiting_input") return { text: "is waiting for your answer" };
  if (a.tool) return { text: `wants to run ${a.tool}`, code: a.summary };
  return { text: "is waiting for your approval" };
}

/** The one loud thing on the board. Quiet single line when nothing needs you. */
export function NeedsYou({ sessions, projects, machines, now }: Props) {
  if (sessions.length === 0) {
    return (
      <section className="flex items-center gap-3 border-b border-line px-5 py-3 text-base text-faint lg:px-10 lg:py-4 lg:text-lg">
        <span aria-hidden className="size-3 rounded-full border-2 border-faint" />
        Nothing needs you right now
      </section>
    );
  }

  return (
    <section aria-label="Needs you" className="border-b-4 border-attn bg-attn/10 px-5 py-5 lg:px-10 lg:py-6">
      <ul className="flex flex-col gap-5">
        {sessions.map((s) => {
          const project = s.project_id != null ? projects.get(s.project_id) : undefined;
          const machine = machines.get(s.machine_id);
          const { text, code } = ask(s);
          const tone = s.status === "error" ? "text-err" : "text-attn";
          return (
            <li key={s.id} className="grid grid-cols-1 items-baseline gap-x-8 lg:grid-cols-[1fr_auto]">
              <div className="min-w-0">
                <p className="text-xl leading-tight lg:text-3xl">
                  <span className={`font-bold ${tone}`}>{project?.name ?? "Unknown project"}</span>{" "}
                  <span className="text-mute">on {machine?.name ?? s.machine_id}</span> {text}
                </p>
                {code && <p className="mt-1 line-clamp-2 break-words font-mono text-base text-ink/90 lg:truncate lg:text-xl">{code}</p>}
              </div>
              <p className={`tabular text-base lg:text-2xl ${tone}`}>
                {s.status === "error" ? `${since(s.status_at, now)} ago` : `waiting ${since(s.status_at, now)}`}
              </p>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
