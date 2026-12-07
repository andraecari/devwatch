import { useEffect, useMemo, useState } from "react";
import { Badge } from "./components/Badge";
import { Feed } from "./components/Feed";
import { Login } from "./components/Login";
import { Machines } from "./components/Machines";
import { NeedsYou } from "./components/NeedsYou";
import { Sessions } from "./components/Sessions";
import { Tiles } from "./components/Tiles";
import { bySessionPriority, clockTime, needsYou } from "./format";
import { type Connection, useLiveState, useNow } from "./live";
import type { Project, Session, State } from "./types";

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

type Layout = "tiles" | "list";

/** Tiles or list, remembered per browser. ?layout=list in the URL also works (handy for a kiosk). */
function useLayout(): [Layout, (l: Layout) => void] {
  const [layout, setLayout] = useState<Layout>(() => {
    const fromUrl = new URLSearchParams(window.location.search).get("layout");
    const saved = fromUrl ?? localStorage.getItem("devwatch.layout");
    return saved === "list" ? "list" : "tiles";
  });
  useEffect(() => localStorage.setItem("devwatch.layout", layout), [layout]);
  return [layout, setLayout];
}

type Size = "s" | "m" | "l";
const SCALE: Record<Size, number> = { s: 0.7, m: 0.85, l: 1 }; // l fits two tiles per row

/** Text size, remembered per browser. ?size=s|m|l in the URL also works. */
function useSize(): [Size, (s: Size) => void] {
  const [size, setSize] = useState<Size>(() => {
    const saved = new URLSearchParams(window.location.search).get("size") ?? localStorage.getItem("devwatch.size");
    return saved === "s" || saved === "m" ? saved : "l";
  });
  useEffect(() => {
    localStorage.setItem("devwatch.size", size);
    document.documentElement.style.setProperty("--dw-scale", String(SCALE[size]));
  }, [size]);
  return [size, setSize];
}

/** A small segmented control, like the Tiles/List switch. */
function Segmented<T extends string>({ label, options, value, onChange, uppercase = false }: {
  label: string;
  options: readonly T[];
  value: T;
  onChange: (v: T) => void;
  uppercase?: boolean;
}) {
  return (
    <div role="group" aria-label={label} className="hidden gap-1 rounded-md bg-line/60 p-1 text-base lg:flex">
      {options.map((o) => (
        <button
          key={o}
          type="button"
          aria-pressed={value === o}
          onClick={() => onChange(o)}
          className={`rounded px-3 py-0.5 focus-visible:outline-2 focus-visible:outline-active ${uppercase ? "uppercase" : "capitalize"} ${value === o ? "bg-bg text-ink" : "text-mute hover:text-ink"}`}
        >
          {o}
        </button>
      ))}
    </div>
  );
}

function Board({ state, connection, now }: { state: State; connection: Connection; now: number }) {
  const [layout, setLayout] = useLayout();
  const [size, setSize] = useSize();
  const [showHidden, setShowHidden] = useState(false);
  const view = useMemo(() => arrange(state, now, showHidden), [state, now, showHidden]);
  const machines = useMemo(() => new Map(state.machines.map((m) => [m.id, m])), [state.machines]);
  const projects = useMemo(() => new Map(state.projects.map((p) => [p.id, p])), [state.projects]);

  return (
    <div className="flex min-h-screen flex-col lg:grid lg:h-screen lg:grid-rows-[auto_minmax(0,1fr)] lg:overflow-hidden">
      <header className="flex flex-wrap items-baseline justify-between gap-x-6 px-5 pt-5 pb-3 lg:px-10 lg:pt-6 lg:pb-4">
        <div className="flex items-baseline gap-4 lg:gap-8">
          <h1 className="text-xl font-bold lg:text-2xl">DevWatch</h1>
          <p className="flex flex-wrap gap-2 text-base lg:text-xl">
            {view.counts.length ? (
              view.counts.map((c) => (
                <Badge key={c.label} tone={c.tone}>
                  {c.n} {c.label}
                </Badge>
              ))
            ) : (
              <span className="text-mute">No open sessions</span>
            )}
            {view.hidden > 0 && (
              <button
                type="button"
                aria-pressed={showHidden}
                onClick={() => setShowHidden(!showHidden)}
                className="rounded px-2 text-faint hover:text-ink focus-visible:outline-2 focus-visible:outline-active"
              >
                {showHidden ? `Hide ${view.hidden} again` : `${view.hidden} hidden`}
              </button>
            )}
          </p>
        </div>
        <div className="flex items-baseline gap-8">
          {connection !== "live" && <p className="text-base text-attn lg:text-xl">Connection lost, reconnecting…</p>}
          <Segmented label="Text size" options={["s", "m", "l"] as const} value={size} onChange={setSize} uppercase />
          <Segmented label="Layout" options={["tiles", "list"] as const} value={layout} onChange={setLayout} />
          <p className="tabular text-xl lg:text-3xl">{clockTime(new Date(now).toISOString())}</p>
        </div>
      </header>


      <div className="flex flex-1 flex-col lg:grid lg:min-h-0 lg:grid-cols-[minmax(0,1fr)_30rem]">
        <main className="lg:min-h-0 lg:overflow-hidden lg:[mask-image:linear-gradient(to_bottom,black_88%,transparent)]">
          <NeedsYou sessions={view.needsYou} projects={projects} machines={machines} now={now} />
          {layout === "tiles" ? (
            <Tiles groups={view.groups} quietProjects={view.quietProjects} machines={machines} now={now} />
          ) : (
            <Sessions groups={view.groups} quietProjects={view.quietProjects} machines={machines} now={now} />
          )}
        </main>
        <aside className="flex flex-col border-t border-line bg-raised/50 lg:min-h-0 lg:border-t-0 lg:border-l">
          <Feed events={state.events} machines={machines} />
          <Machines machines={state.machines} sessions={state.sessions} now={now} />
        </aside>
      </div>
    </div>
  );
}

function arrange(state: State, now: number, showHidden: boolean) {
  // Ended sessions are done with, and so are hidden ones unless asked for; their projects drop to "Recent".
  const open = state.sessions.filter((s) => s.status !== "ended");
  const hidden = open.filter((s) => s.hidden).length;
  const visible = open.filter((s) => showHidden || !s.hidden).sort(bySessionPriority);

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

  const count = (pred: (s: Session) => boolean) => visible.filter((s) => !s.hidden && pred(s)).length;
  const counts = [
    { label: "need you", n: count(needsYou), tone: "attn" as const },
    { label: "working", n: count((s) => s.status === "working"), tone: "work" as const },
    { label: "active", n: count((s) => s.status === "active"), tone: "active" as const },
    { label: "idle", n: count((s) => s.status === "idle" || s.status === "stale"), tone: "idle" as const },
  ].filter((c) => c.n > 0);

  return { needsYou: visible.filter(needsYou), groups, quietProjects, counts, hidden };
}
