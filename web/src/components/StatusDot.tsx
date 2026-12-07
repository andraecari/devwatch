import { STATUS } from "../format";
import type { Session } from "../types";

/** Filled dot: status confirmed by an event. Hollow ring: status guessed from silence. */
export function StatusDot({ session, size = "size-3.5" }: { session: Session; size?: string }) {
  const style = STATUS[session.status];
  const guessed = session.status_source === "inferred" || session.status === "stale";
  const hollow = guessed || session.status === "ended";
  return (
    <span
      aria-hidden
      className={[
        "inline-block shrink-0 rounded-full border-2",
        size,
        hollow ? "border-current bg-transparent" : style.dot,
        hollow ? style.text : "",
        session.status === "working" && !guessed ? "motion-safe:animate-breathe" : "",
      ].join(" ")}
    />
  );
}

export function StatusLabel({ session }: { session: Session }) {
  const style = STATUS[session.status];
  const guessed = session.status_source === "inferred" && session.status !== "stale";
  return (
    <span className={`flex items-center gap-3 font-bold whitespace-nowrap ${style.text}`}>
      <StatusDot session={session} />
      <span>
        {session.stale_reason === "offline" ? "Machine offline" : style.label}
        {guessed && <span className="font-normal text-faint"> (guess)</span>}
      </span>
    </span>
  );
}
