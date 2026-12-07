import { useState } from "react";
import type { Session } from "../types";

/**
 * Hide an idle session from the board (it comes back on its own when it does anything),
 * or bring a hidden one back. Nothing happens to the session itself.
 */
export function HideButton({ session: s }: { session: Session }) {
  const [busy, setBusy] = useState(false);
  if (!s.hidden && s.status !== "idle") return null;
  const action = s.hidden ? "unhide" : "hide";

  const click = async () => {
    setBusy(true);
    try {
      await fetch(`/api/v1/sessions/${s.id}/${action}`, { method: "POST" });
    } finally {
      setBusy(false); // the live stream brings the new state
    }
  };

  return (
    <button
      type="button"
      onClick={click}
      disabled={busy}
      title={s.hidden ? "Show this session on the board again" : "Hide from the board until it does something"}
      className="rounded px-2 py-0.5 text-base text-faint hover:bg-line/60 hover:text-ink focus-visible:outline-2 focus-visible:outline-active disabled:opacity-50"
    >
      {s.hidden ? "Unhide" : "Hide"}
    </button>
  );
}
