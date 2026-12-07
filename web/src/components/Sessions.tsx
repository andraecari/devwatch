import { aheadBehind, basename, changes, since } from "../format";
import type { Machine, Project, Repo, Session } from "../types";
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
    <div className="flex flex-col gap-7 px-5 py-6 lg:px-10">
      {groups.map(({ project, sessions }) => (
        <section key={project?.id ?? `none-${sessions[0].id}`}>
          <ProjectHeading project={project} sessions={sessions} machines={machines} now={now} />
          <ul className="mt-3 flex flex-col gap-5 lg:gap-4">
            {sessions.map((s) => (
              <SessionRow key={s.id} session={s} machine={machines.get(s.machine_id)} now={now} />
            ))}
          </ul>
        </section>
      ))}

      {quietProjects.length > 0 && (
        <section>
          <h2 className="text-base text-mute lg:text-lg">Other projects</h2>
          <ul className="mt-3 flex flex-col gap-2 text-base lg:text-lg">
            {quietProjects.map((p) => {
              const repo = p.repos[0];
              return (
                <li key={p.id} className="grid grid-cols-[minmax(0,1fr)_minmax(0,1.6fr)_3.5rem] gap-x-4 text-mute lg:grid-cols-[minmax(0,1fr)_minmax(0,1.6fr)_6rem] lg:gap-x-6">
                  <span className="truncate text-ink">{p.name}</span>
                  <span className="truncate">{repo ? <RepoLine repo={repo} /> : null}</span>
                  <span className="tabular text-right">{since(p.last_activity_at, now)}</span>
                </li>
              );
            })}
          </ul>
        </section>
      )}
    </div>
  );
}

function ProjectHeading({ project, sessions, machines, now }: {
  project: Project | undefined;
  sessions: Session[];
  machines: Map<string, Machine>;
  now: number;
}) {
  const repos = project?.repos ?? [];
  // Show git state for the machines/worktrees these sessions are on, falling back to any.
  const relevant = repos.filter((r) =>
    sessions.some((s) => s.machine_id === r.machine_id && (s.worktree_path ?? null) === (r.worktree_path ?? null)),
  );
  const shown = relevant.length ? relevant : repos.slice(0, 1);
  const severalMachines = new Set(shown.map((r) => r.machine_id)).size > 1;
  const commit = shown[0]?.last_commit;

  return (
    <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1 border-b border-line pb-2 lg:flex-nowrap lg:gap-x-8">
      <h2 className="shrink-0 text-2xl font-bold tracking-tight lg:text-[2.1rem]">{project?.name ?? "No project"}</h2>
      {shown.map((r) => (
        <span key={`${r.machine_id}${r.worktree_path}`} className="min-w-0 break-words text-base text-mute lg:shrink-0 lg:text-xl">
          <RepoLine repo={r} />
          {(severalMachines || r.is_worktree) && (
            <span className="text-faint">
              {" "}
              {r.is_worktree ? `worktree ${basename(r.worktree_path)}` : ""}
              {severalMachines ? ` on ${machines.get(r.machine_id)?.name ?? r.machine_id}` : ""}
            </span>
          )}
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

function RepoLine({ repo }: { repo: Repo }) {
  const ab = aheadBehind(repo);
  return (
    <>
      <span className="font-mono text-ink/90">{repo.detached ? "detached" : repo.branch}</span>
      <span className={repo.changed_files ? "text-attn/90" : ""}> {changes(repo)}</span>
      {ab && <span> {ab}</span>}
    </>
  );
}

function SessionRow({ session: s, machine, now }: { session: Session; machine?: Machine; now: number }) {
  const a = s.activity;
  const ended = s.status === "ended";
  const headline = a?.description ?? (a?.summary && a.tool !== "Bash" ? a.summary : a?.tool);
  const code = a?.description ? a.summary : a?.tool === "Bash" ? a.summary : undefined;
  const pathLike = !a?.description && a?.summary && a.tool !== "Bash";

  return (
    <li className={`${ROW} text-lg lg:text-2xl ${ended ? "opacity-50" : ""}`}>
      <div className="order-1 lg:order-none">
        <StatusLabel session={s} />
      </div>
      <div className={`order-3 min-w-0 ${WIDE}`}>
        <p className="line-clamp-2 break-words">{s.title ?? <span className="text-mute">{s.cwd ?? "Untitled session"}</span>}</p>
      </div>
      <div className={`order-4 min-w-0 ${WIDE}`}>
        {a ? (
          <>
            <p className={`line-clamp-2 break-words ${s.status === "working" ? "" : "text-mute"} ${pathLike ? "font-mono" : ""}`}
               title={headline}>
              {headline}
            </p>
            {code && <p className="mt-1 line-clamp-2 break-words font-mono text-sm text-mute lg:text-lg" title={code}>{code}</p>}
          </>
        ) : (
          <p className="text-faint">No tool activity yet</p>
        )}
      </div>
      <p className={`order-5 truncate text-base text-faint lg:text-2xl lg:text-mute ${WIDE}`}>{machine?.name ?? s.machine_id}</p>
      <p className="order-2 tabular text-right text-mute lg:order-none" title={`Since ${new Date(s.status_at).toLocaleString()}`}>
        {since(s.status_at, now)}
      </p>
    </li>
  );
}
