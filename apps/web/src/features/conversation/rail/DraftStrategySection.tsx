"use client";

import type { DraftSnapshot } from "@strategist/shared";
import { ChevronDown } from "lucide-react";
import { useState, type ReactElement } from "react";

import { cn } from "@/lib/utils/cn";
import { formatCount } from "@/lib/utils/pluralize";

import { DraftStepRow, type GeneUrlFn } from "./DraftStepRow";
import { buildDraftTree, type DraftTreeNode } from "./draftTree";
import { RailSection } from "./RailSection";

function DraftTreeItem({
  node,
  activeHandle,
  geneUrl,
}: {
  node: DraftTreeNode;
  activeHandle?: string | null;
  geneUrl?: GeneUrlFn;
}): ReactElement {
  return (
    <li className="flex flex-col gap-1">
      <DraftStepRow
        step={node.step}
        active={activeHandle === node.step.handle}
        {...(geneUrl !== undefined && { geneUrl })}
      />
      {node.children.length > 0 && (
        <ol
          data-testid={`draft-children-${node.step.handle}`}
          className="ml-2 flex flex-col gap-1 border-l border-border/60 pl-2"
        >
          {node.children.map((child) => (
            <DraftTreeItem
              key={child.step.handle}
              node={child}
              {...(activeHandle !== undefined && { activeHandle })}
              {...(geneUrl !== undefined && { geneUrl })}
            />
          ))}
        </ol>
      )}
    </li>
  );
}

export function DraftStrategySection({
  snapshot,
  isStreaming = false,
  geneUrl,
}: {
  snapshot: DraftSnapshot;
  isStreaming?: boolean;
  geneUrl?: GeneUrlFn;
}) {
  const [showExplored, setShowExplored] = useState(false);
  const steps = snapshot.steps ?? [];
  if (steps.length === 0) return null;
  const { roots, explored } = buildDraftTree(steps, snapshot.activeHandle);

  return (
    <RailSection>
      <div data-testid="draft-strategy-section" className="flex flex-col gap-2.5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <span className="rounded bg-primary/10 px-1.5 py-0.5 text-xs font-medium text-primary">
              Draft
            </span>
            {isStreaming && (
              <span className="rounded bg-muted px-1.5 py-0.5 text-xs text-muted-foreground">
                Checking
              </span>
            )}
          </div>
          <span className="text-xs text-muted-foreground">
            {formatCount(steps.length, "step")}
          </span>
        </div>
        <ol className="flex flex-col gap-1.5">
          {roots.map((node) => (
            <DraftTreeItem
              key={node.step.handle}
              node={node}
              {...(snapshot.activeHandle !== undefined && {
                activeHandle: snapshot.activeHandle,
              })}
              {...(geneUrl !== undefined && { geneUrl })}
            />
          ))}
        </ol>
        {explored.length > 0 && (
          <div data-testid="draft-explored-group" className="flex flex-col gap-1.5">
            <button
              type="button"
              aria-expanded={showExplored}
              onClick={() => setShowExplored((open) => !open)}
              className="inline-flex items-center gap-1 self-start text-xs text-muted-foreground transition-colors hover:text-foreground"
            >
              <ChevronDown
                aria-hidden
                className={cn(
                  "size-3 transition-transform",
                  showExplored && "rotate-180",
                )}
              />
              <span>{`Explored (${explored.length})`}</span>
            </button>
            {showExplored && (
              <ol className="flex flex-col gap-1.5">
                {explored.map((step) => (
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
