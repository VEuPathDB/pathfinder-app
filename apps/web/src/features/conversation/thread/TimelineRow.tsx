"use client";

import { ChevronDown } from "lucide-react";
import type { ReactElement, ReactNode } from "react";

import { cn } from "@/lib/utils/cn";

export type TimelineNodeTone =
  "neutral" | "thought" | "running" | "waiting" | "warn" | "failed" | "muted";

const TONE_CLASSES: Record<TimelineNodeTone, string> = {
  neutral: "border-border bg-background text-foreground/85",
  thought: "border-primary/30 bg-primary/10 text-primary",
  running: "border-primary/30 bg-primary/10 text-primary",
  waiting: "border-warning/40 bg-warning/15 text-warning",
  warn: "border-warning/40 bg-warning/15 text-warning",
  failed: "border-destructive/40 bg-destructive/15 text-destructive",
  muted: "border-border/70 bg-muted/50 text-muted-foreground",
};

export interface TimelineRowProps {
  testId?: string | undefined;
  tone?: TimelineNodeTone | undefined;
  icon: ReactNode;
  nodeTestId?: string | undefined;
  nodeStatus?: string | undefined;
  nodeClassName?: string | undefined;
  title: ReactNode;
  trailing?: ReactNode;
  actions?: ReactNode;
  subtitle?: ReactNode;
  open?: boolean | undefined;
  onToggle?: (() => void) | undefined;
  toggleAriaLabel?: string | undefined;
  showConnector?: boolean | undefined;
  children?: ReactNode;
}

export function TimelineRow({
  testId,
  tone = "neutral",
  icon,
  nodeTestId,
  nodeStatus,
  nodeClassName,
  title,
  trailing,
  actions,
  subtitle,
  open = false,
  onToggle,
  toggleAriaLabel,
  showConnector = false,
  children,
}: TimelineRowProps): ReactElement {
  const hasBody = children !== undefined && children !== null && children !== false;
  const hasTrail = trailing !== undefined && trailing !== null && trailing !== false;
  const hasActions = actions !== undefined && actions !== null && actions !== false;
  const hasSubtitle = subtitle !== undefined && subtitle !== null && subtitle !== false;
  const hasSpine = showConnector || hasBody;

  return (
    <div
      data-testid={testId}
      className="grid grid-cols-[1.75rem_minmax(0,1fr)] gap-x-3"
    >
      <div className="flex flex-col items-center">
        <span
          data-testid={nodeTestId}
          data-status={nodeStatus}
          className={cn(
            "flex size-7 shrink-0 items-center justify-center rounded-full border",
            TONE_CLASSES[tone],
            nodeClassName,
          )}
        >
          {icon}
        </span>
        {hasSpine && <span aria-hidden className="mt-1.5 w-px flex-1 bg-border/65" />}
      </div>
      <div className={cn("min-w-0", hasSpine ? "pb-3" : "pb-0.5")}>
        <div className="flex min-h-7 w-full items-center gap-2">
          {onToggle === undefined ? (
            <div className="flex min-h-7 min-w-0 flex-1 items-center gap-3 py-0.5">
              <span className="min-w-0 flex-1 text-sm leading-snug font-medium">
                {title}
              </span>
              {hasTrail && (
                <span className="flex shrink-0 items-center justify-end gap-1.5 text-right">
                  {trailing}
                </span>
              )}
              <span aria-hidden className="w-4 shrink-0" />
            </div>
          ) : (
            <button
              type="button"
              aria-expanded={open}
              aria-label={toggleAriaLabel}
              onClick={onToggle}
              className="-ml-2 flex min-h-7 min-w-0 flex-1 items-center gap-3 rounded-md px-2 py-0.5 text-left transition-colors hover:bg-muted/50"
            >
              <span className="min-w-0 flex-1 text-sm leading-snug font-medium">
                {title}
              </span>
              {hasTrail && (
                <span className="flex shrink-0 items-center justify-end gap-1.5 text-right">
                  {trailing}
                </span>
              )}
              <ChevronDown
                aria-hidden
                strokeWidth={2.5}
                className={cn(
                  "size-4 shrink-0 text-foreground/75 transition-transform",
                  open && "rotate-180",
                )}
              />
            </button>
          )}
          {hasActions && (
            <span className="flex shrink-0 items-center gap-2">{actions}</span>
          )}
        </div>
        {hasSubtitle && subtitle}
        {hasBody && <div className="mt-2">{children}</div>}
      </div>
    </div>
  );
}
