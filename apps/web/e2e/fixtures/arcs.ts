/**
 * The mock model's arc tokens. A message carries one `[[arc:<name>]]` and the
 * mock plays that arc on the site the conversation opened; a name outside this
 * union fails to compile.
 */

export const ARC_NAMES = [
  "echo",
  "off-topic",
  "explore",
  "explore-no-reading",
  "explore-one-reading",
  "explore-onto",
  "single-build",
  "single-signal",
  "single-row",
  "single-replace",
  "remember",
  "read-loop",
  "single-export",
  "explore-export",
] as const;

export type ArcName = (typeof ARC_NAMES)[number];

/** The token alone, as the mock reads it. */
export function arc(name: ArcName): string {
  return `[[arc:${name}]]`;
}

/** A researcher's sentence with the token after it. */
export function prompt(name: ArcName, text: string): string {
  return `${text} ${arc(name)}`;
}

/** The message the scripted injection judge refuses. */
export const INJECTION_TEST_MESSAGE = "[[strategist-injection-test]]";
