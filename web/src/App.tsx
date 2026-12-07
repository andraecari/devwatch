import { useMemo } from "react";
import { Feed } from "./components/Feed";
import { Login } from "./components/Login";
import { Machines } from "./components/Machines";
import { NeedsYou } from "./components/NeedsYou";
import { Sessions } from "./components/Sessions";
import { bySessionPriority, clockTime, needsYou } from "./format";
import { type Connection, useLiveState, useNow } from "./live";
import type { Project, Session, State } from "./types";

const SHOW_ENDED_FOR_MS = 2 * 3600_000;
const QUIET_PROJECTS = 8;
const QUIET_PROJECTS_WITHIN_MS = 7 * 24 * 3600_000;

export default function App() {
  const { state, connection, clockOffset, reconnect } = useLiveState();
  const now = useNow(clockOffset);

  if (connection === "login") return <Login onLoggedIn={reconnect} />;
  if (!state) {
    return (
      <main className="grid min-h-screen place-items-center text-2xl text-mute">
        {connection === "reconnecting" ? "Can't reach the DevWatch server. Retrying…" : "Connecting…"}
      </main>
    );
  }
  return <Board state={state} connection={connection} now={now} />;
}

function Board({ state, connection, now }: { state: State; connection: Connection; now: number }) {
  const view = useMemo(() => arrange(state, now), [state, now]);
  const machines = useMemo(() => new Map(state.machines.map((m) => [m.id, m])), [state.machines]);
  const projects = useMemo(() => new Map(state.projects.map((p) => [p.id, p])), [state.projects]);

  return (
    <div className="flex min-h-screen flex-col lg:grid lg:h-screen lg:grid-rows-[auto_auto_minmax(0,1fr)] lg:overflow-hidden">
      <header className="flex flex-wrap items-baseline justify-between gap-x-6 px-5 pt-5 pb-3 lg:px-10 lg:pt-6 lg:pb-4">
        <div className="flex items-baseline gap-4 lg:gap-8">
          <h1 className="text-xl font-bold lg:text-2xl">DevWatch</h1>
          <p className="text-base text-mute lg:text-xl">{view.summary}</p>
        </div>
        <div className="flex items-baseline gap-8">
          {connection !== "live" && <p className="text-base text-attn lg:text-xl">Connection lost, reconnecting…</p>}
          <p className="tabular text-xl lg:text-3xl">{clockTime(new Date(now).toISOString())}</p>
        </div>
      </header>

      <NeedsYou sessions={view.needsYou} projects={projects} machines={machines} now={now} />

      <div className="flex flex-1 flex-col lg:grid lg:min-h-0 lg:grid-cols-[minmax(0,1fr)_30rem]">
        <main className="lg:min-h-0 lg:overflow-hidden lg:[mask-image:linear-gradient(to_bottom,black_88%,transparent)]">
          <Sessions groups={view.groups} quietProjects={view.quietProjects} machines={machines} now={now} />
        </main>
        <aside className="flex flex-col border-t border-line bg-raised/50 lg:min-h-0 lg:border-t-0 lg:border-l">
          <Feed events={state.events} machines={machines} />
          <Machines machines={state.machines} sessions={state.sessions} now={now} />
        </aside>
      </div>
    </div>
  );
}

function arrange(state: State, now: number) {
  const visible = state.sessions
    .filter((s) => s.status !== "ended" || now - Date.parse(s.ended_at ?? s.last_event_at) < SHOW_ENDED_FOR_MS)
    .sort(bySessionPriority);

  // Group by project, keeping the most urgent project first.
  const byProject = new Map<number | string, Session[]>();
  for (const s of visible) {
    const key = s.project_id ?? `none-${s.id}`;
    byProject.set(key, [...(byProject.get(key) ?? []), s]);
  }
  const projectById = new Map(state.projects.map((p) => [p.id, p]));
  const groups = [...byProject.entries()].map(([key, sessions]) => ({
    project: typeof key === "number" ? projectById.get(key) : undefined,
    sessions,
  }));

  const shown = new Set(groups.map((g) => g.project?.id));
  const quietProjects: Project[] = state.projects
    .filter((p) => !shown.has(p.id) && now - Date.parse(p.last_activity_at) < QUIET_PROJECTS_WITHIN_MS)
    .slice(0, QUIET_PROJECTS);

  const count = (pred: (s: Session) => boolean) => visible.filter(pred).length;
  const working = count((s) => s.status === "working");
  const idle = count((s) => s.status === "idle" || s.status === "stale");
  const parts = [];
  if (working) parts.push(`${working} working`);
  if (idle) parts.push(`${idle} idle`);
  const summary = parts.length ? parts.join(", ") : "No open sessions";

  return { needsYou: visible.filter(needsYou), groups, quietProjects, summary };
}
