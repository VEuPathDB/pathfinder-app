import { COMBINE_OP_LABELS, type CombineOp } from "@strategist/shared";

/** The labels an earlier release gave, which a stored combine may still carry. */
export const RETIRED_OPERATOR_LABELS: readonly string[] = [
  "Minus (reversed)",
  "Colocated",
];

const LABELS: ReadonlySet<string> = new Set([
  ...Object.values(COMBINE_OP_LABELS),
  ...RETIRED_OPERATOR_LABELS,
]);

function isCombineOp(operator: string): operator is CombineOp {
  return Object.hasOwn(COMBINE_OP_LABELS, operator);
}

export function operatorLabel(operator: string): string {
  return isCombineOp(operator) ? COMBINE_OP_LABELS[operator] : operator;
}

/** Whether a name is an operator's label, now or before, and not a researcher's. */
export function isOperatorLabel(name: string): boolean {
  return LABELS.has(name);
}
