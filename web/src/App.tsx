import { type ReactNode, useEffect, useMemo, useState } from "react";
import { Badge } from "./components/Badge";
import { Feed } from "./components/Feed";
import { Login } from "./components/Login";
import { Machines } from "./components/Machines";
import { NeedsYou } from "./components/NeedsYou";
import { QuietProjects, Sessions } from "./components/Sessions";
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

const TEXT_STEPS = [0.85, 1, 1.15, 1.3, 1.5];

/** Text size on its own (the layout stays put), remembered per browser. ?text=1.3 in the URL also works. */
function useTextSize(): [number, (step: number) => void] {
  const [text, setText] = useState<number>(() => {
    const saved = Number(new URLSearchParams(window.location.search).get("text") ?? localStorage.getItem("devwatch.text"));
    return TEXT_STEPS.includes(saved) ? saved : 1;
  });
  useEffect(() => {
    localStorage.setItem("devwatch.text", String(text));
    document.documentElement.style.setProperty("--dw-text", String(text));
  }, [text]);
  const step = (by: number) => {
    const i = TEXT_STEPS.indexOf(text) + by;
    if (i >= 0 && i < TEXT_STEPS.length) setText(TEXT_STEPS[i]);
  };
  return [text, step];
}

/** A smaller and a bigger A. Shown on phones too, where the S/M/L switch isn't. */
function TextSize({ text, step }: { text: number; step: (by: number) => void }) {
  const button = "rounded px-2.5 leading-none text-mute hover:text-ink disabled:opacity-35 disabled:hover:text-mute focus-visible:outline-2 focus-visible:outline-active";
  return (
    <div role="group" aria-label={`Text size ${Math.round(text * 100)}%`} className="flex items-center gap-1 rounded-md bg-line/60 p-1">
      <button type="button" aria-label="Smaller text" title="Smaller text" onClick={() => step(-1)}
        disabled={text === TEXT_STEPS[0]} className={`${button} py-1 text-[0.95rem]`}>
        A
      </button>
      <button type="button" aria-label="Bigger text" title="Bigger text" onClick={() => step(1)}
        disabled={text === TEXT_STEPS[TEXT_STEPS.length - 1]} className={`${button} py-0.5 text-[1.3rem]`}>
        A
      </button>
    </div>
  );
}

const icon = "block size-[1.15em]";
const LAYOUT_ICONS: Record<Layout, ReactNode> = {
  tiles: (
    <svg viewBox="0 0 16 16" fill="currentColor" aria-hidden className={icon}>
      <rect x="1.5" y="1.5" width="5.5" height="5.5" rx="1.2" />
      <rect x="9" y="1.5" width="5.5" height="5.5" rx="1.2" />
      <rect x="1.5" y="9" width="5.5" height="5.5" rx="1.2" />
      <rect x="9" y="9" width="5.5" height="5.5" rx="1.2" />
    </svg>
  ),
  list: (
    <svg viewBox="0 0 16 16" fill="currentColor" aria-hidden className={icon}>
      <rect x="1.5" y="2" width="13" height="2.5" rx="1" />
      <rect x="1.5" y="6.75" width="13" height="2.5" rx="1" />
      <rect x="1.5" y="11.5" width="13" height="2.5" rx="1" />
    </svg>
  ),
};

/** A small segmented control, like the Tiles/List switch. */
function Segmented<T extends string>({ label, options, value, onChange, uppercase = false, icons }: {
  label: string;
  options: readonly T[];
  value: T;
  onChange: (v: T) => void;
  uppercase?: boolean;
  /** Show an icon instead of the option's name (the name becomes its label and tooltip). */
  icons?: Record<T, ReactNode>;
}) {
  return (
    <div role="group" aria-label={label} className="hidden gap-1 rounded-md bg-line/60 p-1 text-base lg:flex">
      {options.map((o) => (
        <button
          key={o}
          type="button"
          aria-pressed={value === o}
          onClick={() => onChange(o)}
          aria-label={icons ? o : undefined}
          title={icons ? o.charAt(0).toUpperCase() + o.slice(1) : undefined}
          className={`rounded px-3 py-0.5 focus-visible:outline-2 focus-visible:outline-active ${uppercase ? "uppercase" : "capitalize"} ${value === o ? "bg-bg text-ink" : "text-mute hover:text-ink"}`}
        >
          {icons ? icons[o] : o}
        </button>
      ))}
    </div>
  );
}

function Board({ state, connection, now }: { state: State; connection: Connection; now: number }) {
  const [layout, setLayout] = useLayout();
  const [size, setSize] = useSize();
  const [text, stepText] = useTextSize();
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
        <div className="flex items-center gap-4 lg:gap-8">
          {connection !== "live" && <p className="text-base text-attn lg:text-xl">Connection lost, reconnecting…</p>}
          <div className="lg:hidden">
            <TextSize text={text} step={stepText} />
          </div>
          <p className="tabular text-xl lg:text-3xl">{clockTime(new Date(now).toISOString())}</p>
        </div>
      </header>


      <div className="flex flex-1 flex-col lg:grid lg:min-h-0 lg:grid-cols-[minmax(0,1fr)_30rem]">
        <main className="flex flex-col lg:min-h-0">
          <div className="lg:min-h-0 lg:flex-1 lg:overflow-hidden lg:[mask-image:linear-gradient(to_bottom,black_88%,transparent)]">
          <NeedsYou sessions={view.needsYou} projects={projects} machines={machines} now={now} />
          {layout === "tiles" ? (
            <Tiles groups={view.groups} quietProjects={view.quietProjects} machines={machines} now={now} />
          ) : (
            <Sessions groups={view.groups} quietProjects={view.quietProjects} machines={machines} now={now} />
          )}
          </div>
          {/* Projects with no open sessions, pinned to the bottom; scrolls sideways when there are many. */}
          <QuietProjects projects={view.quietProjects} now={now} />
        </main>
        <aside className="flex flex-col border-t border-line bg-raised/50 lg:min-h-0 lg:border-t-0 lg:border-l">
          <Feed events={state.events} machines={machines} />
          <Machines machines={state.machines} sessions={state.sessions} now={now} />
          {/* Display settings: set once, so they live at the bottom of the side column (phones get aA in the header). */}
          <section aria-label="Display" className="hidden items-center justify-between gap-3 border-t border-line px-8 py-4 lg:flex">
            <TextSize text={text} step={stepText} />
            <Segmented label="Board size" options={["s", "m", "l"] as const} value={size} onChange={setSize} uppercase />
            <Segmented label="Layout" options={["tiles", "list"] as const} value={layout} onChange={setLayout} icons={LAYOUT_ICONS} />
          </section>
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
