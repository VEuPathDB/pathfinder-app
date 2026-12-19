"use client";

import type { EdaComputeSummary } from "@strategist/shared/generated/types/EdaComputeSummary";

import { volcanoCutSentence } from "@/lib/eda/comparison";
import { useEdaStore } from "@/state/eda";

import { CellShell } from "./CellShell";

const MUTED = "text-xs text-foreground/75";

function comparisonSentence(compute: EdaComputeSummary): string {
  return `${compute.method} compares ${compute.groupA.join(", ")} (group A) with ${compute.groupB.join(", ")} (group B) on ${compute.comparatorVariable}, reading ${compute.valueVariable} per ${compute.identifierVariable}.`;
}

/** The comparison the analysis holds, as one sentence. The site's notebook edits it. */
export function ComparisonSummary() {
  const compute = useEdaStore((s) => s.analysis?.compute ?? null);
  const thresholds = useEdaStore((s) => s.volcanoThresholds);
  const hasVolcano = useEdaStore((s) => s.viz["volcano"] !== undefined);
  return (
    <CellShell title="Comparison" subtitle={null} testId="eda-comparison-summary">
      {compute === null ? (
        <p data-testid="eda-comparison-none" className={MUTED}>
          No comparison has run on this analysis. Ask for one in the conversation.
        </p>
      ) : (
        <div className="space-y-1">
          <p
            data-testid="eda-comparison-sentence"
            className="text-sm leading-relaxed text-foreground"
          >
            {comparisonSentence(compute)}
          </p>
          {hasVolcano ? (
            <p data-testid="eda-comparison-cut" className={MUTED}>
              {volcanoCutSentence(thresholds, {
                groupA: compute.groupA,
                groupB: compute.groupB,
              })}
            </p>
          ) : null}
        </div>
      )}
    </CellShell>
  );
}
