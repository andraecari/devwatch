// MOCK-UP ONLY: fake subagents so the design can be previewed with ?mock=subagents.
// Not real data; delete once subagents come from the server.
import type { State, Subagent } from "./types";

export function withMockSubagents(state: State): State {
  if (!new URLSearchParams(window.location.search).has("mock")) return state;
  const now = Date.parse(state.now);
  const ago = (s: number) => new Date(now - s * 1000).toISOString();
  const byTitle: Record<string, Subagent[]> = {
    "Build the live dashboard": [
      { agent_id: "a1", agent_type: "Explore", label: "Find where hook events are parsed", status: "running",
        activity: { tool: "Read", summary: "collector/devwatch_collector/hook.py" }, status_at: ago(70) },
      { agent_id: "a2", agent_type: "general-purpose", label: "Run the server tests in Docker", status: "running",
        activity: { tool: "Bash", description: "Run server tests", summary: "docker run --rm devwatch-server-test" }, status_at: ago(30) },
      { agent_id: "a3", agent_type: "web-fetch", label: "Read the Claude Code hooks docs", status: "done",
        activity: { tool: "WebFetch", summary: "code.claude.com" }, status_at: ago(150) },
    ],
    "Clean up the build output": [
      { agent_id: "b1", agent_type: "Explore", label: "Check what writes to dist/", status: "done",
        activity: { tool: "Grep" }, status_at: ago(200) },
    ],
  };
  return {
    ...state,
    sessions: state.sessions.map((s) => (s.title && byTitle[s.title] ? { ...s, subagents: byTitle[s.title] } : s)),
  };
}
