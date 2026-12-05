import type { SavedSetFact, StepFact, TurnFacts } from "@strategist/shared";

type Written = "sizeText" | "resultText" | "countRows" | "caveatsText";

export function facts(data: Omit<TurnFacts, Written> & Partial<TurnFacts>): TurnFacts {
  return {
    sizeText: null,
    resultText: null,
    countRows: [],
    caveatsText: null,
    ...data,
  };
}

export function step(
  stepId: string,
  displayName: string,
  countText: string,
  more: Partial<StepFact> = {},
): StepFact {
  return { stepId, displayName, countText, removalLines: [], ...more };
}

export function saved(
  name: string,
  text: string,
  more: Partial<SavedSetFact> = {},
): SavedSetFact {
  return { kind: "gene_set", name, text, ...more };
}
