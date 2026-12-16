/** Count the meaningful steps in a strategy: searches and transforms, no combines. */
export function countStrategySteps(steps: readonly { kind?: string | null }[]): number {
  let count = 0;
  for (const step of steps) {
    if (step.kind !== "combine") count += 1;
  }
  return count;
}
