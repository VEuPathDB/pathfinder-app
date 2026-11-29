"use client";

import type { Step } from "@strategist/shared";
import { Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { PrivateListMark } from "@/features/strategy/graph/components/CompactRows";
import { inferStepKind } from "@/features/strategy/graph/kind";
import { orphanRoots } from "@/features/strategy/graph/orphans";
import { stepName } from "@/features/strategy/graph/utils/stepTitle";
import { cn } from "@/lib/utils/cn";

const KIND_DOT: Record<string, string> = {
  search: "bg-[hsl(var(--kind-leaf))]",
  combine: "bg-[hsl(var(--kind-combine))]",
  transform: "bg-[hsl(var(--kind-transform))]",
};

interface DisconnectedSectionProps {
  orphans: Step[];
  privateStepIds?: ReadonlySet<string>;
  onRemoveOrphans?: (stepIds: string[]) => void;
}

export function CompactDisconnectedSection({
  orphans,
  privateStepIds,
  onRemoveOrphans,
}: DisconnectedSectionProps) {
  return (
    <section
      data-testid="compact-strategy-orphans"
      className="rounded-md border border-dashed border-warning/40 bg-warning/10 p-2"
    >
      <header className="mb-1 flex items-center justify-between gap-2 px-1 text-xs font-medium text-warning">
        <span>{orphans.length} disconnected</span>
        {onRemoveOrphans !== undefined && (
          <Button
            type="button"
            size="xs"
            variant="ghost"
            onClick={() => onRemoveOrphans(orphanRoots(orphans).map((step) => step.id))}
            className="h-6 gap-1 px-1.5 text-xs text-warning hover:text-warning"
          >
            <Trash2 className="size-3" aria-hidden /> Remove all
          </Button>
        )}
      </header>
      {onRemoveOrphans !== undefined && (
        <p className="px-1 pb-1 text-xs text-muted-foreground">
          These steps aren&apos;t connected and block save. Remove them, or ask
          Strategist to connect them.
        </p>
      )}
      <ol className="flex flex-col gap-0.5">
        {orphans.map((step) => (
          <OrphanRow
            key={step.id}
            step={step}
            isPrivate={privateStepIds?.has(step.id) ?? false}
          />
        ))}
      </ol>
    </section>
  );
}

interface OrphanRowProps {
  step: Step;
  isPrivate: boolean;
}

function OrphanRow({ step, isPrivate }: OrphanRowProps) {
  const kind = inferStepKind(step);
  const dot = KIND_DOT[kind] ?? "bg-muted";
  return (
    <li>
      <div
        data-testid={`compact-orphan-row-${step.id}`}
        className="flex w-full items-center gap-2 rounded-md px-2 py-1 text-left text-xs"
      >
        <span
          aria-hidden
          className={cn("inline-block size-2 shrink-0 rounded-full", dot)}
        />
        <span className="flex-1 truncate">{stepName(step)}</span>
        {isPrivate && <PrivateListMark stepId={step.id} />}
      </div>
    </li>
  );
}
