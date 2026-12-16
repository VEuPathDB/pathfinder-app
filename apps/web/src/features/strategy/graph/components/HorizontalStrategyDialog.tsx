"use client";

import type { StepMark, Strategy } from "@strategist/shared";

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import type { StepSelection } from "@/features/strategy/graph/components/CompactRows";
import { HorizontalPipeline } from "@/features/strategy/graph/components/HorizontalPipeline";
import { OpenInSiteLink } from "@/lib/components/OpenInSiteLink";
import { countNoun } from "@/lib/utils/countNoun";

export interface HorizontalStrategyDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  strategy: Strategy;
  siteId: string;
  wdkUrl?: string | null;
  marks?: ReadonlyMap<string, StepMark>;
  stepSelection?: StepSelection;
}

export function HorizontalStrategyDialog({
  open,
  onOpenChange,
  strategy,
  siteId,
  wdkUrl,
  marks,
  stepSelection,
}: HorizontalStrategyDialogProps) {
  const root = strategy.steps.find((step) => step.id === strategy.rootStepId) ?? null;
  const size = root?.estimatedSize;
  const recordType = root?.recordType ?? strategy.recordType;
  const summary =
    typeof size === "number"
      ? `${size.toLocaleString()} ${countNoun(recordType, size)} across ${strategy.steps.length} steps`
      : `${strategy.steps.length} steps`;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="flex max-h-[85vh] flex-col gap-3 overflow-hidden sm:max-w-[92vw] lg:max-w-5xl">
        <DialogHeader className="flex flex-row flex-wrap items-start justify-between gap-2 pr-6">
          <div className="space-y-1">
            <DialogTitle>{strategy.name || "Strategy diagram"}</DialogTitle>
            <DialogDescription>{summary}</DialogDescription>
          </div>
          {wdkUrl != null && wdkUrl !== "" && (
            <OpenInSiteLink href={wdkUrl} siteId={siteId} opens="strategy" />
          )}
        </DialogHeader>
        <div className="flex-1 overflow-auto rounded-lg border border-border/70 bg-muted/20 p-4">
          <HorizontalPipeline
            strategy={strategy}
            showDetails
            {...(marks !== undefined && { marks })}
            {...(stepSelection !== undefined && { stepSelection })}
          />
        </div>
        {stepSelection !== undefined && (
          <p className="text-xs text-muted-foreground">
            Click any step to focus it in the conversation.
          </p>
        )}
      </DialogContent>
    </Dialog>
  );
}
