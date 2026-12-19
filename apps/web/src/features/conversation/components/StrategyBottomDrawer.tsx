"use client";

import type { StepMark, Strategy } from "@strategist/shared";
import { ChevronDown, ChevronUp, GitBranch, PanelRightOpen } from "lucide-react";
import { useState, type ReactElement } from "react";
import { useEventListener } from "usehooks-ts";

import type { StepSelection } from "@/features/strategy/graph/components/CompactRows";
import { HorizontalPipeline } from "@/features/strategy/graph/components/HorizontalPipeline";
import { cn } from "@/lib/utils/cn";
import { countNoun } from "@/lib/utils/countNoun";
import { useRightRailStore } from "@/state/useRightRailStore";

export interface StrategyBottomDrawerProps {
  strategy: Strategy | null;
  conversationId?: string;
  marks?: ReadonlyMap<string, StepMark>;
  stepSelection?: StepSelection;
  activeStepLabel?: string | null;
}

const DEFAULT_DRAWER_HEIGHT_PX = 250;
const MIN_DRAWER_HEIGHT_PX = 160;
const MAX_DRAWER_VH_RATIO = 0.7;

export function StrategyBottomDrawer({
  strategy,
  conversationId,
  marks,
  stepSelection,
  activeStepLabel,
}: StrategyBottomDrawerProps): ReactElement | null {
  const [open, setOpen] = useState(true);
  const [heightPx, setHeightPx] = useState(DEFAULT_DRAWER_HEIGHT_PX);
  const [dragState, setDragState] = useState<{
    startY: number;
    startHeight: number;
  } | null>(null);
  const rightOpenPanel = useRightRailStore((s) => s.openPanel);
  const openPanelId = useRightRailStore((s) => s.openPanelId);

  useEventListener("mousemove", (event: MouseEvent) => {
    if (dragState === null) return;
    const maxHeight = Math.max(
      MIN_DRAWER_HEIGHT_PX,
      Math.floor(window.innerHeight * MAX_DRAWER_VH_RATIO),
    );
    const delta = dragState.startY - event.clientY;
    setHeightPx(
      Math.min(
        maxHeight,
        Math.max(MIN_DRAWER_HEIGHT_PX, dragState.startHeight + delta),
      ),
    );
  });

  useEventListener("mouseup", () => {
    if (dragState !== null) setDragState(null);
  });

  if (strategy === null || strategy.steps.length === 0) return null;

  // Hide the bottom drawer when the vertical Strategy rail is open so only
  // one strategy surface occupies the workspace at a time.
  if (rightOpenPanel === "strategy") return null;

  const root = strategy.steps.find((step) => step.id === strategy.rootStepId) ?? null;
  const stepCount = strategy.steps.length;
  const rootCount = root?.estimatedSize;

  return (
    <section
      data-testid="strategy-bottom-drawer"
      aria-label="Strategy diagram"
      className={cn(
        "flex shrink-0 flex-col border-t border-border bg-card",
        dragState !== null && "select-none",
      )}
      style={open ? { height: `${heightPx}px` } : undefined}
    >
      {open && (
        <div
          role="separator"
          aria-orientation="horizontal"
          aria-label="Resize strategy drawer"
          data-testid="strategy-drawer-resize-handle"
          onMouseDown={(event) => {
            event.preventDefault();
            setDragState({ startY: event.clientY, startHeight: heightPx });
          }}
          className="group flex h-2 shrink-0 cursor-ns-resize items-center justify-center bg-muted/20 transition-colors hover:bg-primary/15"
        >
          <span
            aria-hidden
            className="h-0.5 w-10 rounded-full bg-border transition-colors group-hover:bg-primary/60"
          />
        </div>
      )}
      <div className="flex shrink-0 items-center gap-2 border-b border-border/50 px-4 py-1.5 text-xs">
        <button
          type="button"
          data-testid="strategy-bottom-drawer-toggle"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
          className="flex min-w-0 flex-1 items-center gap-2 py-0.5 text-left transition-colors hover:text-primary"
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
              className="hidden max-w-52 truncate rounded bg-primary/10 px-1.5 py-0.5 font-medium text-primary sm:inline-block"
              title={activeStepLabel}
            >
              {activeStepLabel}
            </span>
          )}
        </button>
        <button
          type="button"
          data-testid="strategy-switch-vertical"
          onClick={() => openPanelId(conversationId ?? strategy.id, "strategy", {})}
          className="inline-flex shrink-0 items-center gap-1 rounded-md border border-border/70 bg-background px-2 py-1 text-xs font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
        >
          <PanelRightOpen className="size-3.5" aria-hidden />
          <span>Vertical view</span>
        </button>
      </div>
      {open && (
        <div
          data-testid="strategy-bottom-drawer-body"
          className="min-h-0 flex-1 overflow-auto bg-muted/25 px-3 py-2"
        >
          <HorizontalPipeline
            strategy={strategy}
            showDetails
            {...(marks !== undefined && { marks })}
            {...(stepSelection !== undefined && { stepSelection })}
          />
        </div>
      )}
    </section>
  );
}
