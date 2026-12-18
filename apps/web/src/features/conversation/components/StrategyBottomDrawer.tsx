"use client";

import type { StepMark, Strategy } from "@strategist/shared";
import { ChevronDown, ChevronUp, GitBranch } from "lucide-react";
import { useState, type ReactElement } from "react";

import type { StepSelection } from "@/features/strategy/graph/components/CompactRows";
import { HorizontalPipeline } from "@/features/strategy/graph/components/HorizontalPipeline";
import { countNoun } from "@/lib/utils/countNoun";
import { cn } from "@/lib/utils/cn";

export interface StrategyBottomDrawerProps {
  strategy: Strategy | null;
  marks?: ReadonlyMap<string, StepMark>;
  stepSelection?: StepSelection;
  activeStepLabel?: string | null;
}

export function StrategyBottomDrawer({
  strategy,
  marks,
  stepSelection,
  activeStepLabel,
}: StrategyBottomDrawerProps): ReactElement | null {
  const [open, setOpen] = useState(false);

  if (strategy === null || strategy.steps.length === 0) return null;

  const root = strategy.steps.find((step) => step.id === strategy.rootStepId) ?? null;
  const stepCount = strategy.steps.length;
  const rootCount = root?.estimatedSize;

  return (
    <section
      data-testid="strategy-bottom-drawer"
      aria-label="Strategy diagram"
      className="shrink-0 border-t border-border bg-card"
    >
      <button
        type="button"
        data-testid="strategy-bottom-drawer-toggle"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className="flex w-full items-center gap-2 px-4 py-2 text-left text-xs transition-colors hover:bg-muted/50"
      >
        {open ? (
          <ChevronDown
            className="size-4 shrink-0 text-foreground/75"
            strokeWidth={2.5}
            aria-hidden
          />
        ) : (
          <ChevronUp
            className="size-4 shrink-0 text-foreground/75"
            strokeWidth={2.5}
            aria-hidden
          />
        )}
        <GitBranch className="size-3.5 shrink-0 text-primary" aria-hidden />
        <span className="truncate font-semibold text-foreground">
          {strategy.name || "Strategy"}
        </span>
        <span className="shrink-0 text-muted-foreground tabular-nums">
          {`${stepCount} ${countNoun("strategy step", stepCount)}`}
          {typeof rootCount === "number"
            ? ` · ${rootCount.toLocaleString()} genes`
            : ""}
        </span>
        {activeStepLabel != null && activeStepLabel !== "" && (
          <span
            className="ml-auto hidden max-w-52 truncate rounded bg-primary/10 px-1.5 py-0.5 font-medium text-primary sm:inline-block"
            title={activeStepLabel}
          >
            {activeStepLabel}
          </span>
        )}
      </button>
      <div
        className={cn(
          "overflow-auto border-t border-border/60 bg-muted/15 px-3",
          open ? "max-h-[38vh] py-2" : "hidden",
        )}
      >
        {open && (
          <HorizontalPipeline
            strategy={strategy}
            showDetails
            {...(marks !== undefined && { marks })}
            {...(stepSelection !== undefined && { stepSelection })}
          />
        )}
      </div>
    </section>
  );
}
