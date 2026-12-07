import { clockTime, describe } from "../format";
import type { FeedEvent, Machine } from "../types";
import { Badge } from "./Badge";

export function Feed({ events, machines }: { events: FeedEvent[]; machines: Map<string, Machine> }) {
  const severalMachines = machines.size > 1;
  return (
    <section aria-label="Activity" className="flex min-h-0 flex-col lg:flex-1">
      <h2 className="px-5 pt-6 text-base text-mute lg:px-8 lg:pt-7 lg:text-lg">Activity</h2>
      {events.length === 0 ? (
        <p className="px-5 pt-3 text-base text-faint lg:px-8 lg:text-lg">Nothing yet.</p>
      ) : (
        <ol className="mt-3 flex min-h-0 flex-col gap-3 px-5 pb-6 max-lg:[&>li:nth-child(n+16)]:hidden lg:overflow-hidden lg:px-8 lg:pb-0 lg:[mask-image:linear-gradient(to_bottom,black_80%,transparent)]">
          {events.map((e) => {
            const { badge, tone, text, code } = describe(e);
            return (
              <li key={e.event_id} className="grid grid-cols-[minmax(6.5rem,auto)_minmax(0,1fr)] gap-x-3 text-base leading-snug lg:grid-cols-[minmax(7.5rem,auto)_minmax(0,1fr)] lg:gap-x-4 lg:text-lg">
                <time className="tabular whitespace-nowrap text-faint" dateTime={e.occurred_at}>
                  {clockTime(e.occurred_at, true)}
                </time>
                <div className="min-w-0">
                  <p className="truncate">
                    <span className="font-bold">{e.project_name ?? "?"}</span>
                    {e.agent_id && !e.type.startsWith("subagent.") && (
                      <>
                        {" "}
                        <Badge tone="work" title={e.agent_label ?? undefined}>↳ {e.agent_type ?? "subagent"}</Badge>
                      </>
                    )}
                    {severalMachines && (
                      <>
                        {" "}
                        <Badge tone="idle">{machines.get(e.machine_id)?.name ?? ""}</Badge>
                      </>
                    )}
                  </p>
                  <p className="line-clamp-2 break-words text-mute">
                    <Badge tone={tone}>{badge}</Badge> {text}
                  </p>
                  {code && <p className="truncate font-mono text-sm text-faint lg:text-base">{code}</p>}
                </div>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
