"use client";

import type { ReactElement } from "react";

import { StatusCheckIcon } from "@/lib/components/StatusCheckIcon";
import { StatusErrorIcon } from "@/lib/components/StatusErrorIcon";

export type TaskOutcome = "running" | "success" | "failure";

export interface TaskRowProps {
  label: string;
  percent: number | null;
  message: string | null;
  estimatedSeconds: number | null;
  outcome: TaskOutcome;
  error: string | null;
  /** The line the tool wrote about this call, which stands in for the bare
   * outcome once the task succeeds. */
  summary?: string | null;
}

/** Every task reports progress once a worker starts it, so a task with no
 * report yet waits in the queue. */
function amountOf(
  outcome: TaskOutcome,
  percent: number | null,
  summary: string | null,
): string {
  if (outcome === "success") return summary ?? "Completed";
  if (outcome === "failure") return "Failed";
  if (percent === null) return "Queued";
  return `${String(Math.round(percent * 100))}%`;
}

function Badge({ outcome, pct }: { outcome: TaskOutcome; pct: number }): ReactElement {
  if (outcome === "success") return <StatusCheckIcon className="size-5" />;
  if (outcome === "failure") return <StatusErrorIcon className="size-5" />;
  return (
    <span
      className="size-5 shrink-0 rounded-full"
      style={{
        background: `conic-gradient(var(--color-primary) ${String(pct)}%, var(--color-muted) 0)`,
      }}
      aria-hidden
    />
  );
}

export function TaskRow({
  label,
  percent,
  message,
  estimatedSeconds,
  outcome,
  error,
  summary = null,
}: TaskRowProps): ReactElement {
  const pct = Math.round((percent ?? 0) * 100);
  const running = outcome === "running";
  return (
    <div data-testid="task-row">
      <div className="flex h-8 items-center gap-2">
        <Badge outcome={outcome} pct={pct} />
        <span className="truncate text-sm font-medium text-foreground" title={label}>
          {label}
        </span>
        {running && estimatedSeconds !== null && (
          <span data-testid="task-row-elapsed" className="text-xs text-foreground/75">
            ~{estimatedSeconds} s
          </span>
        )}
        <span
          data-testid="task-row-status"
          className="ml-auto min-w-0 truncate text-xs text-foreground/75 tabular-nums"
        >
          {amountOf(outcome, percent, summary)}
        </span>
      </div>
      <div data-testid="data-task-progress" className="text-xs">
        {running && message !== null && (
          <div className="text-foreground/75">{message}</div>
        )}
        <div className="mt-0.5 h-1 overflow-hidden rounded-full bg-muted">
          <div
            data-testid="progress-bar-fill"
            className="h-full rounded-full bg-primary transition-all"
            style={{ width: `${String(pct)}%` }}
          />
        </div>
      </div>
      {outcome === "failure" && error !== null && (
        <p className="mt-1 text-xs text-destructive">{error}</p>
      )}
    </div>
  );
}
