"use client";

import type { StepMark } from "@strategist/shared";
import { Bookmark, ChevronDown, ChevronRight, Layers } from "lucide-react";
import { useState, type ReactNode } from "react";

import type { StepSelection } from "@/features/strategy/graph/components/CompactRows";
import { countNoun } from "@/lib/utils/countNoun";

export function HorizontalNestedBranch({
  name,
  isSavedSubstrategy,
  stepCount,
  geneCount,
  children,
}: {
  name: string;
  isSavedSubstrategy: boolean;
  stepCount: number;
  geneCount?: number | null | undefined;
  marks?: ReadonlyMap<string, StepMark>;
  stepSelection?: StepSelection;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const GroupIcon = isSavedSubstrategy ? Bookmark : Layers;
  const ToggleIcon = open ? ChevronDown : ChevronRight;

  if (!open) {
    return (
      <button
        type="button"
        data-testid="horizontal-nested-toggle"
        aria-expanded={false}
        onClick={() => setOpen(true)}
        className="flex min-w-44 max-w-60 items-center gap-2 rounded-lg border border-dashed border-primary/45 bg-primary/5 px-3 py-2 text-left transition-colors hover:bg-primary/10"
      >
        <ToggleIcon
          className="size-4 shrink-0 text-primary"
          strokeWidth={2.5}
          aria-hidden
        />
        <GroupIcon className="size-3.5 shrink-0 text-primary" aria-hidden />
        <div className="min-w-0 flex-1">
          <p className="truncate text-xs font-semibold text-foreground">{name}</p>
          <p className="text-xs text-muted-foreground tabular-nums">
            {`${stepCount} ${countNoun("step", stepCount)}`}
            {typeof geneCount === "number"
              ? ` · ${geneCount.toLocaleString()} genes`
              : ""}
          </p>
        </div>
      </button>
    );
  }

  return (
    <div
      data-testid="horizontal-nested-expanded"
      className="rounded-lg border border-dashed border-primary/45 bg-muted/25 px-3 py-2.5"
    >
      <button
        type="button"
        data-testid="horizontal-nested-toggle"
        aria-expanded={true}
        onClick={() => setOpen(false)}
        className="mb-2 flex items-center gap-1.5 rounded px-1 py-0.5 text-xs font-medium text-primary transition-colors hover:bg-primary/10"
      >
        <ToggleIcon className="size-4 shrink-0" strokeWidth={2.5} aria-hidden />
        <GroupIcon className="size-3.5 shrink-0" aria-hidden />
        <span className="truncate font-semibold">{name}</span>
        <span className="text-muted-foreground tabular-nums">
          {`(${stepCount} ${countNoun("step", stepCount)})`}
        </span>
      </button>
      {children}
    </div>
  );
}
