import { aheadBehind, basename, changes, since } from "../format";
import type { Machine, Project, Repo, Session } from "../types";
import { StatusLabel } from "./StatusDot";

interface Props {
  groups: { project: Project | undefined; sessions: Session[] }[];
  quietProjects: Project[];
  machines: Map<string, Machine>;
  now: number;
}

const ROW = "grid grid-cols-[14.5rem_minmax(0,1fr)_minmax(0,1.5fr)_9rem_4.5rem] items-baseline gap-x-6";

export function Sessions({ groups, quietProjects, machines, now }: Props) {
  if (groups.length === 0 && quietProjects.length === 0) {
    return (
      <div className="px-10 py-16 text-2xl text-mute">
        <p className="text-ink">No Claude Code sessions yet.</p>
        <p className="mt-2 max-w-[48ch]">
          Start one on any machine with the collector installed and it shows up here on its own.
        </p>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-7 px-10 py-6">
      {groups.map(({ project, sessions }) => (
        <section key={project?.id ?? `none-${sessions[0].id}`}>
          <ProjectHeading project={project} sessions={sessions} machines={machines} now={now} />
          <ul className="mt-3 flex flex-col gap-4">
            {sessions.map((s) => (
              <SessionRow key={s.id} session={s} machine={machines.get(s.machine_id)} now={now} />
            ))}
          </ul>
        </section>
      ))}

      {quietProjects.length > 0 && (
        <section>
          <h2 className="text-lg text-mute">Other projects</h2>
          <ul className="mt-3 flex flex-col gap-2 text-lg">
            {quietProjects.map((p) => {
              const repo = p.repos[0];
              return (
                <li key={p.id} className="grid grid-cols-[minmax(0,1fr)_minmax(0,1.6fr)_6rem] gap-x-6 text-mute">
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
    <div className="flex items-baseline gap-x-8 border-b border-line pb-2">
      <h2 className="shrink-0 text-[2.1rem] font-bold tracking-tight">{project?.name ?? "No project"}</h2>
      {shown.map((r) => (
        <span key={`${r.machine_id}${r.worktree_path}`} className="shrink-0 text-xl text-mute">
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
        <span className="min-w-0 flex-1 truncate text-xl text-faint">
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
    <li className={`${ROW} text-2xl ${ended ? "opacity-50" : ""}`}>
      <StatusLabel session={s} />
      <div className="min-w-0">
        <p className="line-clamp-2 break-words">{s.title ?? <span className="text-mute">{s.cwd ?? "Untitled session"}</span>}</p>
      </div>
      <div className="min-w-0">
        {a ? (
          <>
            <p className={`line-clamp-2 break-words ${s.status === "working" ? "" : "text-mute"} ${pathLike ? "font-mono" : ""}`}
               title={headline}>
              {headline}
            </p>
            {code && <p className="mt-1 line-clamp-2 break-words font-mono text-lg text-mute" title={code}>{code}</p>}
          </>
        ) : (
          <p className="text-faint">No tool activity yet</p>
        )}
      </div>
      <p className="truncate text-mute">{machine?.name ?? s.machine_id}</p>
      <p className="tabular text-right text-mute" title={`Since ${new Date(s.status_at).toLocaleString()}`}>
        {since(s.status_at, now)}
      </p>
    </li>
  );
}
