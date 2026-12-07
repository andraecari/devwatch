import { useEffect, useRef, useState } from "react";
import { basename, since } from "../format";
import type { Machine, Project, Repo, Session } from "../types";
import { Badge } from "./Badge";
import { HideButton } from "./HideButton";
import { StatusLabel } from "./StatusDot";

interface Props {
  groups: { project: Project | undefined; sessions: Session[] }[];
  quietProjects: Project[];
  machines: Map<string, Machine>;
  now: number;
}

// Phones: status and time on one line, then title, activity and machine stacked.
// Large screens: one row of five columns.
const ROW =
  "grid grid-cols-[minmax(0,1fr)_auto] items-baseline gap-x-4 gap-y-1 " +
  "lg:grid-cols-[14.5rem_minmax(0,1fr)_minmax(0,1.5fr)_9rem_4.5rem] lg:gap-x-6 lg:gap-y-0";
const WIDE = "col-span-2 lg:col-span-1 lg:order-none";

/** Rail color for a project: its most urgent session (sessions arrive sorted by urgency). */
export function railColor(sessions: Session[]): string {
  switch (sessions[0]?.status) {
    case "awaiting_approval":
    case "awaiting_input":
      return "bg-attn";
    case "error":
      return "bg-err";
    case "working":
      return "bg-work";
    case "active":
      return "bg-active";
    case "idle":
      return "bg-idle/60";
    default:
      return "bg-line";
  }
}

/** Projects with no open sessions: "Recent" stays put, the chips slide sideways with arrows and faded edges. */
export function QuietProjects({ projects, now }: { projects: Project[]; now: number }) {
  const row = useRef<HTMLDivElement>(null);
  const [more, setMore] = useState({ left: false, right: false });

  useEffect(() => {
    const el = row.current;
    if (!el) return;
    const update = () =>
      setMore({ left: el.scrollLeft > 1, right: el.scrollLeft + el.clientWidth < el.scrollWidth - 1 });
    update();
    el.addEventListener("scroll", update, { passive: true });
    const resize = new ResizeObserver(update);
    resize.observe(el);
    return () => {
      el.removeEventListener("scroll", update);
      resize.disconnect();
    };
  }, [projects.length]);

  if (projects.length === 0) return null;
  const slide = (dir: number) => row.current?.scrollBy({ left: dir * row.current.clientWidth * 0.8, behavior: "smooth" });
  const fade = `linear-gradient(to right, ${more.left ? "transparent, black 3rem" : "black"}, ${more.right ? "black calc(100% - 3rem), transparent" : "black"})`;
  const arrow =
    "absolute top-1/2 z-10 grid size-8 -translate-y-1/2 place-items-center rounded-full border border-line bg-raised " +
    "text-xl leading-none text-mute shadow-md hover:text-ink focus-visible:outline-2 focus-visible:outline-active";

  return (
    <section aria-label="Recent projects" className="flex items-center gap-3 border-t border-line px-5 py-3 text-base lg:px-10 lg:text-lg">
      <h2 className="shrink-0 text-mute">Recent</h2>
      <div className="relative min-w-0 flex-1">
        <div
          ref={row}
          className="flex gap-2.5 overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
          style={{ maskImage: fade, WebkitMaskImage: fade }}
        >
          {projects.map((p) => {
            const repo = p.repos[0];
            return (
              <span key={p.id} className="flex shrink-0 items-center gap-2 whitespace-nowrap rounded-md bg-raised py-1 pr-3 pl-3">
                <span className="font-bold text-ink/90">{p.name}</span>
                {repo && (
                  <>
                    <Badge mono>{repo.detached ? "detached" : repo.branch}</Badge>
                    {repo.changed_files ? <Badge tone="attn">{repo.changed_files} changed</Badge> : null}
                  </>
                )}
                <span className="tabular text-faint">{since(p.last_activity_at, now)}</span>
              </span>
            );
          })}
        </div>
        {more.left && (
          <button type="button" aria-label="Scroll recent projects left" onClick={() => slide(-1)} className={`${arrow} left-0`}>
            ‹
          </button>
        )}
        {more.right && (
          <button type="button" aria-label="Scroll recent projects right" onClick={() => slide(1)} className={`${arrow} right-0`}>
            ›
          </button>
        )}
      </div>
    </section>
  );
}

export function Sessions({ groups, quietProjects, machines, now }: Props) {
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
    <div className="flex flex-col gap-9 px-5 py-6 lg:gap-12 lg:px-10 lg:py-8">
      {groups.map(({ project, sessions }) => (
        <section key={project?.id ?? `none-${sessions[0].id}`} className="relative pl-5 lg:pl-7">
          <span aria-hidden className={`absolute inset-y-0 left-0 w-1 rounded-full lg:w-1.5 ${railColor(sessions)}`} />
          <ProjectHeading project={project} sessions={sessions} machines={machines} now={now} />
          <ul className="mt-3 flex flex-col gap-5 lg:gap-4">
            {sessions.map((s) => (
              <SessionRow key={s.id} session={s} machine={machines.get(s.machine_id)} now={now} />
            ))}
          </ul>
        </section>
      ))}

    </div>
  );
}

/** The repo states to show for a project: the ones on the machines/worktrees its sessions use. */
export function reposFor(project: Project | undefined, sessions: Session[]): Repo[] {
  const repos = project?.repos ?? [];
  const relevant = repos.filter((r) =>
    sessions.some((s) => s.machine_id === r.machine_id && (s.worktree_path ?? null) === (r.worktree_path ?? null)),
  );
  return relevant.length ? relevant : repos.slice(0, 1);
}

function ProjectHeading({ project, sessions, machines, now }: {
  project: Project | undefined;
  sessions: Session[];
  machines: Map<string, Machine>;
  now: number;
}) {
  const shown = reposFor(project, sessions);
  const severalMachines = new Set(shown.map((r) => r.machine_id)).size > 1;
  const commit = shown[0]?.last_commit;

  return (
    <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1 border-b border-line pb-2 lg:flex-nowrap lg:gap-x-8">
      <h2 className="shrink-0 text-2xl font-bold tracking-tight lg:text-[calc(2.1rem*var(--dw-text,1))]">{project?.name ?? "No project"}</h2>
      {shown.map((r) => (
        <span key={`${r.machine_id}${r.worktree_path}`} className="flex min-w-0 flex-wrap items-center gap-2 text-base lg:shrink-0 lg:text-xl">
          <RepoLine repo={r} />
          {r.is_worktree && <Badge tone="active">worktree {basename(r.worktree_path)}</Badge>}
          {severalMachines && <Badge>{machines.get(r.machine_id)?.name ?? r.machine_id}</Badge>}
        </span>
      ))}
      {commit && (
        <span className="min-w-0 basis-full truncate text-base text-faint lg:flex-1 lg:basis-auto lg:text-xl">
          Last commit {since(commit.at, now)} ago: {commit.subject}
        </span>
      )}
    </div>
  );
}

export function RepoLine({ repo }: { repo: Repo }) {
  return (
    <>
      <Badge mono title="Branch">{repo.detached ? "detached" : repo.branch}</Badge>
      {repo.changed_files ? (
        <Badge tone="attn" title={`${repo.staged} staged, ${repo.unstaged} unstaged, ${repo.untracked} untracked`}>
          {repo.changed_files} changed
        </Badge>
      ) : (
        <Badge tone="ok">clean</Badge>
      )}
      {repo.ahead ? <Badge tone="active" title="Commits not pushed">↑{repo.ahead}</Badge> : null}
      {repo.behind ? <Badge tone="idle" title="Commits to pull">↓{repo.behind}</Badge> : null}
    </>
  );
}

/** "mcp__github__create_issue" -> "github" */
export function toolLabel(tool: string): string {
  return tool.startsWith("mcp__") ? tool.split("__")[1] ?? tool : tool;
}

function SessionRow({ session: s, machine, now }: { session: Session; machine?: Machine; now: number }) {
  const a = s.activity;
  const ended = s.status === "ended";
  // Tool goes in a label; then Claude's description, or the path/command if there isn't one.
  const headline = a?.description ?? a?.summary;
  const code = a?.description ? a.summary : undefined;
  const pathLike = !a?.description && !!a?.summary;

  return (
    <li className={`${ROW} text-lg lg:text-2xl ${ended || s.hidden ? "opacity-50" : ""}`}>
      <div className="order-1 lg:order-none">
        <StatusLabel session={s} />
      </div>
      <div className={`order-3 min-w-0 ${WIDE}`}>
        <p className="line-clamp-2 break-words">{s.title ?? <span className="text-mute">{s.cwd ?? "Untitled session"}</span>}</p>
      </div>
      <div className={`order-4 min-w-0 ${WIDE}`}>
        {a ? (
          <>
            <p className={`line-clamp-2 break-words ${s.status === "working" ? "" : "text-mute"}`} title={headline}>
              {a.tool && <Badge>{toolLabel(a.tool)}</Badge>}{" "}
              <span className={pathLike ? "font-mono text-[0.9em]" : ""}>{headline}</span>
            </p>
            {code && <p className="mt-1 line-clamp-2 break-words font-mono text-sm text-mute lg:text-lg" title={code}>{code}</p>}
          </>
        ) : (
          <p className="text-faint">No tool activity yet</p>
        )}
        {s.subagents.some((a) => a.status === "running") && (
          <p className="mt-1 text-lg">
            <Badge tone="work">
              {s.subagents.filter((a) => a.status === "running").length} subagents running
            </Badge>
          </p>
        )}
      </div>
      <p className={`order-5 flex items-center gap-2 truncate text-base lg:text-2xl ${WIDE}`}>
        <Badge tone={machine?.online === false ? "idle" : "neutral"}>{machine?.name ?? s.machine_id}</Badge>
        <HideButton session={s} />
      </p>
      <p className="order-2 tabular text-right text-mute lg:order-none" title={`Since ${new Date(s.status_at).toLocaleString()}`}>
        {since(s.status_at, now)}
      </p>
    </li>
  );
}
