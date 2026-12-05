import type { Step } from "@strategist/shared";

export function stepName(step: Step): string {
  const given = step.displayName ?? "";
  return given === "" ? (step.searchName ?? step.id) : given;
}
