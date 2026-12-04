import type { Strategy } from "@strategist/shared";

export interface Verdict {
  kind: "built" | "empty";
  title: string;
  detail: string | null;
}

export function reviewVerdict(strategy: Strategy | null): Verdict {
  if ((strategy?.steps.length ?? 0) > 0) {
    return { kind: "built", title: "Built, not checked yet", detail: null };
  }
  return {
    kind: "empty",
    title: "Nothing to review yet",
    detail: "Ask a question and the strategy it builds appears here.",
  };
}
