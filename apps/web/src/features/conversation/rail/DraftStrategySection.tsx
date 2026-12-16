"use client";

import type { DraftSnapshot } from "@strategist/shared";
import { ChevronDown } from "lucide-react";
import { useState } from "react";

import { countStrategySteps } from "@/lib/strategy/stepCount";
import { cn } from "@/lib/utils/cn";
import { formatCount } from "@/lib/utils/pluralize";

import { DraftStepRow, type GeneUrlFn } from "./DraftStepRow";
import { buildDraftWorkspaceView } from "./draftTree";
import { RailSection } from "./RailSection";

export function DraftStrategySection({
  snapshot,
  isStreaming = false,
  geneUrl,
}: {
  snapshot: DraftSnapshot;
  isStreaming?: boolean;
  geneUrl?: GeneUrlFn;
}) {
  const [showAlternatives, setShowAlternatives] = useState(false);
  const steps = snapshot.steps ?? [];
  if (steps.length === 0) return null;
  const { candidateCombines, testedSearches, alternativeCombines } =
    buildDraftWorkspaceView(steps, snapshot.activeHandle);
  const hasCandidate = candidateCombines.length > 0;

  return (
    <RailSection>
      <div data-testid="draft-strategy-section" className="flex flex-col gap-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <span className="rounded bg-primary/10 px-1.5 py-0.5 text-xs font-medium text-primary">
              Draft
            </span>
            {isStreaming && (
              <span className="rounded bg-muted px-1.5 py-0.5 text-xs text-foreground/80">
                Checking
              </span>
            )}
          </div>
          <span className="text-xs text-foreground/75">
            {formatCount(countStrategySteps(steps), "strategy step")}
          </span>
        </div>
        {hasCandidate && (
          <div data-testid="draft-candidate-strategy" className="flex flex-col gap-1.5">
            <h3 className="text-xs font-semibold text-foreground">
              Candidate strategy
            </h3>
            <ol className="flex flex-col gap-1.5">
              {candidateCombines.map(({ step, inputLabels }, idx) => (
                <li key={step.handle}>
                  <DraftStepRow
                    step={step}
                    stepOrder={idx + 1}
                    inputLabels={inputLabels}
                    active={snapshot.activeHandle === step.handle}
                    {...(geneUrl !== undefined && { geneUrl })}
                  />
                </li>
              ))}
            </ol>
          </div>
        )}
        {testedSearches.length > 0 && (
          <div data-testid="draft-tested-searches" className="flex flex-col gap-1.5">
            <h3 className="text-xs font-semibold text-foreground">Tested searches</h3>
            <ol className="flex flex-col gap-1.5">
              {testedSearches.map(({ step, inStrategy }) => (
                <li key={step.handle}>
                  <DraftStepRow
                    step={step}
                    active={snapshot.activeHandle === step.handle}
                    muted={hasCandidate && !inStrategy}
                    {...(hasCandidate && {
                      statusBadge: inStrategy ? "in-strategy" : "set-aside",
                    })}
                    {...(geneUrl !== undefined && { geneUrl })}
                  />
                </li>
              ))}
            </ol>
          </div>
        )}
        {alternativeCombines.length > 0 && (
          <div data-testid="draft-explored-group" className="flex flex-col gap-1.5">
            <button
              type="button"
              aria-expanded={showAlternatives}
              onClick={() => setShowAlternatives((open) => !open)}
              className="inline-flex items-center gap-1 self-start text-xs font-medium text-foreground/80 transition-colors hover:text-foreground"
            >
              <ChevronDown
                aria-hidden
                className={cn(
                  "size-3 transition-transform",
                  showAlternatives && "rotate-180",
                )}
              />
              <span>{`Other combinations tried (${alternativeCombines.length})`}</span>
            </button>
            {showAlternatives && (
              <ol className="flex flex-col gap-1.5">
                {alternativeCombines.map((step) => (
                  <li key={step.handle}>
                    <DraftStepRow
                      step={step}
                      active={false}
                      muted
                      {...(geneUrl !== undefined && { geneUrl })}
                    />
                  </li>
                ))}
              </ol>
            )}
          </div>
        )}
      </div>
    </RailSection>
  );
}
