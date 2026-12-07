import { since } from "../format";
import type { Machine, Project, Session, Subagent } from "../types";
import { Badge } from "./Badge";
import { HideButton } from "./HideButton";
import { QuietProjects, RepoLine, railColor, reposFor, toolLabel } from "./Sessions";
import { StatusLabel } from "./StatusDot";

interface Props {
  groups: { project: Project | undefined; sessions: Session[] }[];
  quietProjects: Project[];
  machines: Map<string, Machine>;
  now: number;
}

/** Title color follows the same rule as the tile's top bar: the project's most urgent session. */
const TITLE: Record<string, string> = {
  "bg-attn": "text-attn",
  "bg-err": "text-err",
  "bg-work": "text-work",
  "bg-active": "text-active",
};

export function Tiles({ groups, quietProjects, machines, now }: Props) {
  if (groups.length === 0 && quietProjects.length === 0) {
    return (
      <div className="px-5 py-12 text-xl text-mute lg:px-10 lg:py-16 lg:text-2xl">
        <p className="text-ink">No Claude Code sessions yet.</p>
        <p className="mt-2 max-w-[48ch]">
          Start one on any machine with the collector installed and it shows up here on its own.
        </p>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-8 px-5 py-6 lg:px-10 lg:py-8">
      <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-[repeat(auto-fill,minmax(36rem,1fr))] lg:gap-6">
        {groups.map(({ project, sessions }) => (
          <Tile key={project?.id ?? `none-${sessions[0].id}`} project={project} sessions={sessions} machines={machines} now={now} />
        ))}
      </div>
      <QuietProjects projects={quietProjects} now={now} />
    </div>
  );
}

function Tile({ project, sessions, machines, now }: {
  project: Project | undefined;
  sessions: Session[];
  machines: Map<string, Machine>;
  now: number;
}) {
  const bar = railColor(sessions);
  const repos = reposFor(project, sessions);
  const commit = repos[0]?.last_commit;
  const quiet = sessions.every((s) => s.status === "ended");

  return (
    <section className={`overflow-hidden rounded-lg bg-raised ${quiet ? "opacity-60" : ""}`}>
      <div aria-hidden className={`h-1.5 ${bar}`} />
      <div className="px-6 pt-4 pb-5">
        <h2 className={`truncate text-[calc(1.9rem*var(--dw-text,1))] font-bold tracking-tight ${TITLE[bar] ?? "text-ink"}`}>
          {project?.name ?? "No project"}
        </h2>
        {repos.length > 0 && (
          <div className="mt-2 flex flex-wrap items-center gap-2 text-lg">
            {repos.map((r) => (
              <RepoLine key={`${r.machine_id}${r.worktree_path}`} repo={r} />
            ))}
          </div>
        )}

        <ul className="mt-4 flex flex-col gap-4 border-t border-line pt-4">
          {sessions.map((s) => (
            <TileSession key={s.id} session={s} machine={machines.get(s.machine_id)} now={now} />
          ))}
        </ul>

        {commit && (
          <p className="mt-4 truncate text-base text-faint">
            Last commit {since(commit.at, now)} ago: {commit.subject}
          </p>
        )}
      </div>
    </section>
  );
}

function TileSession({ session: s, machine, now }: { session: Session; machine?: Machine; now: number }) {
  const a = s.activity;
  const headline = a?.description ?? a?.summary;
  const code = a?.description ? a.summary : undefined;
  return (
    <li className={`text-xl ${s.hidden ? "opacity-50" : ""}`}>
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <StatusLabel session={s} />
        <span className="flex items-center gap-3 text-lg text-mute">
          <Badge tone={machine?.online === false ? "idle" : "neutral"}>{machine?.name ?? s.machine_id}</Badge>
          <span className="tabular">{since(s.status_at, now)}</span>
          <HideButton session={s} />
        </span>
      </div>
      <p className="mt-2 line-clamp-2 break-words">
        {s.title ?? <span className="text-mute">{s.cwd ?? "Untitled session"}</span>}
      </p>
      {a ? (
        <>
          <p className={`mt-1 line-clamp-2 break-words text-lg ${s.status === "working" ? "" : "text-mute"}`} title={headline}>
            {a.tool && <Badge>{toolLabel(a.tool)}</Badge>}{" "}
            <span className={!a.description && a.summary ? "font-mono text-[0.9em]" : ""}>{headline}</span>
          </p>
          {code && <p className="mt-1 line-clamp-2 break-words font-mono text-base text-mute">{code}</p>}
        </>
      ) : (
        <p className="mt-1 text-lg text-faint">No tool activity yet</p>
      )}
      {s.subagents.length > 0 && <Subagents agents={s.subagents} now={now} />}
    </li>
  );
}

/**
 * Helpers the session started, as small tiles hanging off the session in a tree.
 * Running ones first, with blue branches; finished ones fade.
 */
function Subagents({ agents, now }: { agents: Subagent[]; now: number }) {
  const running = agents.filter((a) => a.status === "running");
  const sorted = [...running, ...agents.filter((a) => a.status !== "running")];
  return (
    <div className="mt-4">
      <p className="text-base">
        {running.length > 0 ? (
          <Badge tone="work">
            {running.length} subagent{running.length === 1 ? "" : "s"} running
          </Badge>
        ) : (
          <Badge tone="idle">subagents done</Badge>
        )}
      </p>
      <ul className="ml-[0.7rem] flex flex-col gap-2.5 pt-2.5 pl-6">
        {sorted.map((a) => {
          const done = a.status !== "running";
          const act = a.activity;
          return (
            <li
              key={a.agent_id}
              className={[
                "relative",
                // trunk: continues down past every branch except the last
                "[&:not(:last-child)]:before:absolute [&:not(:last-child)]:before:-left-6 [&:not(:last-child)]:before:top-0",
                "[&:not(:last-child)]:before:-bottom-2.5 [&:not(:last-child)]:before:w-px [&:not(:last-child)]:before:bg-line",
                // branch: an elbow from the trunk into this tile
                "after:absolute after:-top-2.5 after:-left-6 after:h-[2.1rem] after:w-5 after:rounded-bl-lg after:border-b-2 after:border-l-2",
                done ? "after:border-line" : "after:border-work/60",
              ].join(" ")}
            >
              <div className={`overflow-hidden rounded-md bg-bg ${done ? "opacity-55" : ""}`}>
                <div aria-hidden className={`h-1 ${done ? "bg-idle/60" : "bg-work"}`} />
                <div className="px-3 pt-2 pb-2.5">
                  <div className="flex items-center justify-between gap-2 text-base">
                    <p className="min-w-0 truncate">
                      <Badge tone={done ? "idle" : "work"}>{done ? `✓ ${a.agent_type}` : a.agent_type}</Badge>{" "}
                      <span className={`text-lg ${done ? "text-mute" : ""}`}>{a.label}</span>
                    </p>
                    <span className="tabular shrink-0 text-mute">{since(a.status_at, now)}</span>
                  </div>
                  {act && !done && (
                    <p className="mt-1 truncate text-base text-mute">
                      {act.tool && <Badge>{toolLabel(act.tool)}</Badge>}{" "}
                      <span className={act.description ? "" : "font-mono text-[0.9em]"}>{act.description ?? act.summary}</span>
                      {act.description && act.summary && (
                        <span className="font-mono text-[0.9em] text-faint"> {act.summary}</span>
                      )}
                    </p>
                  )}
                </div>
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
