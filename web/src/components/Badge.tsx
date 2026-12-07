import type { ReactNode } from "react";

export type Tone = "neutral" | "work" | "active" | "attn" | "err" | "ok" | "idle";

const TONES: Record<Tone, string> = {
  neutral: "bg-line text-ink/85",
  work: "bg-work/15 text-work",
  active: "bg-active/15 text-active",
  attn: "bg-attn/15 text-attn",
  err: "bg-err/15 text-err",
  ok: "bg-ok/15 text-ok",
  idle: "bg-idle/20 text-mute",
};

/** Small label. Sized in em so it follows the text around it. */
export function Badge({
  children,
  tone = "neutral",
  mono = false,
  dashed = false,
  title,
}: {
  children: ReactNode;
  tone?: Tone;
  mono?: boolean;
  dashed?: boolean;
  title?: string;
}) {
  return (
    <span
      title={title}
      className={[
        "inline-flex shrink-0 items-center gap-[0.4em] rounded-[0.35em] px-[0.5em] py-[0.12em] align-[0.08em] text-[0.78em] leading-tight whitespace-nowrap",
        mono ? "font-mono" : "font-bold",
        dashed ? "border border-dashed border-current bg-transparent text-mute" : TONES[tone],
      ].join(" ")}
    >
      {children}
    </span>
  );
}
