import { clockTime, describe } from "../format";
import type { FeedEvent, Machine } from "../types";

export function Feed({ events, machines }: { events: FeedEvent[]; machines: Map<string, Machine> }) {
  const severalMachines = machines.size > 1;
  return (
    <section aria-label="Activity" className="flex min-h-0 flex-1 flex-col">
      <h2 className="px-8 pt-7 text-lg text-mute">Activity</h2>
      {events.length === 0 ? (
        <p className="px-8 pt-3 text-lg text-faint">Nothing yet.</p>
      ) : (
        <ol className="mt-3 flex min-h-0 flex-col gap-3 overflow-hidden px-8 [mask-image:linear-gradient(to_bottom,black_80%,transparent)]">
          {events.map((e) => {
            const { text, code, tone } = describe(e);
            return (
              <li key={e.event_id} className="grid grid-cols-[6.5rem_minmax(0,1fr)] gap-x-4 text-lg leading-snug">
                <time className="tabular text-faint" dateTime={e.occurred_at}>
                  {clockTime(e.occurred_at, true)}
                </time>
                <div className="min-w-0">
                  <p className="truncate">
                    <span className="font-bold">{e.project_name ?? "?"}</span>
                    {severalMachines && (
                      <span className="text-faint"> {machines.get(e.machine_id)?.name ?? ""}</span>
                    )}
                  </p>
                  <p className={`line-clamp-2 break-words ${tone ?? "text-mute"}`}>{text}</p>
                  {code && <p className="truncate font-mono text-base text-faint">{code}</p>}
                </div>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
