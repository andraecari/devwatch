import { since } from "../format";
import type { Machine, Session } from "../types";

export function Machines({ machines, sessions, now }: { machines: Machine[]; sessions: Session[]; now: number }) {
  return (
    <section aria-label="Machines" className="border-t border-line px-5 py-6 lg:px-8">
      <h2 className="text-base text-mute lg:text-lg">Machines</h2>
      {machines.length === 0 ? (
        <p className="mt-2 text-lg text-faint">No machines registered yet.</p>
      ) : (
        <ul className="mt-3 flex flex-col gap-3">
          {machines.map((m) => {
            const active = sessions.filter((s) => s.machine_id === m.id && s.status !== "ended" && !s.hidden).length;
            return (
              <li key={m.id} className="grid grid-cols-[auto_minmax(0,1fr)_auto] items-baseline gap-x-3 text-lg lg:text-xl">
                <span
                  aria-hidden
                  className={`size-3 translate-y-[-0.1em] rounded-full border-2 ${m.online ? "border-ok bg-ok" : "border-faint"}`}
                />
                <div className="min-w-0">
                  <p className={`truncate font-bold ${m.online ? "" : "text-mute"}`}>{m.name}</p>
                  <p className="truncate text-base text-faint">{m.os_version ?? m.os}</p>
                </div>
                <p className="text-right text-base text-mute lg:text-lg">
                  {m.online
                    ? active === 0
                      ? "online"
                      : `${active} session${active === 1 ? "" : "s"}`
                    : m.last_seen_at
                      ? `offline, last heard ${since(m.last_seen_at, now)} ago`
                      : "never heard from"}
                </p>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
