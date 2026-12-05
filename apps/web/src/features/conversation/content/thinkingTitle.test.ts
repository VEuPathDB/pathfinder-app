import { describe, expect, it } from "vitest";

import { thinkingTitle } from "./thinkingTitle";

describe("thinkingTitle", () => {
  it("reads the first line set wholly in bold", () => {
    const summary = [
      "**Calculating expected overlap**",
      "",
      "The two lists share 41 genes.",
      "",
      "**Checking the background**",
    ].join("\n");

    expect(thinkingTitle(summary)).toBe("Calculating expected overlap");
  });

  it("skips a line that only starts with bold words", () => {
    const summary = "**Note:** the site counts transcripts.\n**Counting genes**";

    expect(thinkingTitle(summary)).toBe("Counting genes");
  });

  it("finds no title in a summary with no bold line", () => {
    expect([
      thinkingTitle("Weighing the filter against the background."),
      thinkingTitle(""),
    ]).toEqual([null, null]);
  });
});
