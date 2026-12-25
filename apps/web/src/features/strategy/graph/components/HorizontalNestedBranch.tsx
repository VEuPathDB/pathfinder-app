"use client";

import type { StepMark } from "@strategist/shared";
import { Bookmark, ChevronDown, ChevronRight, Layers } from "lucide-react";
import { AnimatePresence, MotionConfig, motion } from "motion/react";
import { useState, type ReactNode } from "react";

import type { StepSelection } from "@/features/strategy/graph/components/CompactRows";
import { countNoun } from "@/lib/utils/countNoun";

const UNRAVEL_TRANSITION = {
  duration: 0.22,
  ease: [0.23, 1, 0.32, 1],
} as const;

export function HorizontalNestedBranch({
  name,
  isSavedSubstrategy,
  stepCount,
  geneCount,
  recordType = "gene",
  children,
}: {
  name: string;
  isSavedSubstrategy: boolean;
  stepCount: number;
  geneCount?: number | null | undefined;
  recordType?: string;
  marks?: ReadonlyMap<string, StepMark>;
  stepSelection?: StepSelection;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const GroupIcon = isSavedSubstrategy ? Bookmark : Layers;
  const ToggleIcon = open ? ChevronDown : ChevronRight;

  return (
    <MotionConfig reducedMotion="user">
      <div className="flex flex-col items-center">
        <AnimatePresence initial={false} mode="wait">
          {!open ? (
            <motion.button
              key="collapsed"
              type="button"
              data-testid="horizontal-nested-toggle"
              aria-expanded={false}
              onClick={() => setOpen(true)}
              initial={{ opacity: 0, scale: 0.96 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.96 }}
              transition={UNRAVEL_TRANSITION}
              className="flex max-w-60 min-w-44 items-center gap-2 rounded-lg border border-dashed border-primary/45 bg-card px-3 py-2 text-left shadow-2xs transition-colors hover:bg-primary/5"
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
                    ? ` · ${geneCount.toLocaleString()} ${countNoun(recordType, geneCount)}`
                    : ""}
                </p>
              </div>
            </motion.button>
          ) : (
            <motion.div
              key="expanded"
              data-testid="horizontal-nested-expanded"
              initial={{ opacity: 0, scale: 0.94, height: 0 }}
              animate={{ opacity: 1, scale: 1, height: "auto" }}
              exit={{ opacity: 0, scale: 0.94, height: 0 }}
              transition={UNRAVEL_TRANSITION}
              className="origin-bottom overflow-hidden rounded-lg border border-dashed border-primary/45 bg-card/80 px-3 py-2.5 shadow-2xs"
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
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </MotionConfig>
  );
}
