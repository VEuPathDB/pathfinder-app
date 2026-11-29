import type { Step, StepKind } from "@strategist/shared";
import { inferStepKind } from "@/features/strategy/graph/kind";
import { isOperatorLabel, operatorLabel } from "@/features/strategy/operators";

/**
 * The name a step shows in the step list, or "" when it has none. A combine is
 * named by its operation unless a researcher named it: an operator's label
 * and the search name WDK gives an unnamed step are not names.
 */
export function stepTitle(step: Step, kind: StepKind): string {
  const given = step.displayName ?? "";
  if (kind !== "combine") return given;
  if (given !== "" && given !== step.searchName && !isOperatorLabel(given)) {
    return given;
  }
  const operator = step.operator ?? "";
  return operator === "" ? "Combine" : operatorLabel(operator);
}

export function stepName(step: Step): string {
  const title = stepTitle(step, inferStepKind(step));
  return title === "" ? (step.searchName ?? step.id) : title;
}
