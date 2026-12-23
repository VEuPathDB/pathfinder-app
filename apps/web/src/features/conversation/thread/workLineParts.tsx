"use client";

import { ChevronDown } from "lucide-react";
import type { ReactElement, ReactNode } from "react";

import { Shimmer } from "@/components/ai-elements/shimmer";
import { cn } from "@/lib/utils/cn";
import { countNoun } from "@/lib/utils/countNoun";

import { formatElapsed, useNowSeconds } from "../content/statusClock";

export function WorkLineToggle({
  label,
  open,
  onToggle,
  children,
}: {
  label: string;
  open: boolean;
  onToggle: () => void;
  children?: ReactNode;
}): ReactElement {
  return (
    <button
      type="button"
      onClick={onToggle}
      aria-expanded={open}
      aria-label={label}
      className="flex shrink-0 items-center gap-0.5 text-xs text-muted-foreground hover:text-foreground"
    >
      <ChevronDown
        strokeWidth={2.5}
        className={cn("size-4 shrink-0 transition-transform", open && "rotate-180")}
      />
      {children}
    </button>
  );
}

export function WorkLineElapsed({ since }: { since: number }): ReactElement {
  const now = useNowSeconds();
  return (
    <p
      data-testid="work-line-elapsed"
      className="mt-0.5 text-sm text-muted-foreground tabular-nums"
    >
      {formatElapsed(now - since)}
    </p>
  );
}

export function WorkLineWaiting({ wait }: { wait: string }): ReactElement {
  return (
    <p data-testid="work-line-waiting" className="mt-0.5 text-sm text-muted-foreground">
      <Shimmer as="span" duration={1.2}>
        {wait}
      </Shimmer>
    </p>
  );
}

export function callCount(count: number): string {
  return count === 1 ? "1 call" : `${String(count)} calls`;
}

export function formatLookupBadge(
  localCount: number,
  otherCount: number,
  linksToPortal = true,
): string {
  const parts: string[] = [];
  if (localCount > 0) parts.push(`${localCount} ${countNoun("search", localCount)}`);
  if (otherCount > 0) {
    const noun = countNoun("dataset", otherCount);
    parts.push(
      linksToPortal
        ? `+${otherCount} ${noun} on VEuPathDB`
        : `+${otherCount} ${noun} on other sites`,
    );
  }
  return parts.join(", ");
}
