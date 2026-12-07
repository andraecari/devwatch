import { type FormEvent, useState } from "react";

export function Login({ onLoggedIn }: { onLoggedIn: () => void }) {
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const r = await fetch("/api/v1/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password }),
      });
      if (r.ok) onLoggedIn();
      else setError(r.status === 401 ? "Wrong password." : `Login failed (HTTP ${r.status}).`);
    } catch {
      setError("Can't reach the DevWatch server.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="grid min-h-screen place-items-center">
      <form onSubmit={submit} className="flex w-[22rem] flex-col gap-4">
        <h1 className="text-3xl font-bold">DevWatch</h1>
        <label className="flex flex-col gap-2 text-lg text-mute">
          Dashboard password
          <input
            type="password"
            autoFocus
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="rounded-md border border-line bg-raised px-4 py-3 text-xl text-ink outline-none focus-visible:border-active focus-visible:ring-2 focus-visible:ring-active/40"
          />
        </label>
        {error && <p className="text-lg text-err">{error}</p>}
        <button
          type="submit"
          disabled={busy || !password}
          className="rounded-md bg-active px-4 py-3 text-xl font-bold text-bg disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-active"
        >
          {busy ? "Logging in…" : "Log in"}
        </button>
      </form>
    </main>
  );
}
