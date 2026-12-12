import { describe, expect, it } from "vitest";
import { formatCount, pluralize } from "./pluralize";

describe("pluralize", () => {
  it("pluralizes consonant+y, vowel+y, sibilant, and regular nouns", () => {
    expect(pluralize("")).toBe("");
    expect(pluralize("memory")).toBe("memories");
    expect(pluralize("study")).toBe("studies");
    expect(pluralize("strategy")).toBe("strategies");
    expect(pluralize("pathway")).toBe("pathways");
    expect(pluralize("day")).toBe("days");
    expect(pluralize("search")).toBe("searches");
    expect(pluralize("match")).toBe("matches");
    expect(pluralize("box")).toBe("boxes");
    expect(pluralize("class")).toBe("classes");
    expect(pluralize("buzz")).toBe("buzzes");
    expect(pluralize("dish")).toBe("dishes");
    expect(pluralize("gene")).toBe("genes");
  });
});

describe("formatCount", () => {
  it("formats singular, plural, and explicit irregular overrides", () => {
    expect(formatCount(0, "memory")).toBe("0 memories");
    expect(formatCount(1, "memory")).toBe("1 memory");
    expect(formatCount(2, "memory")).toBe("2 memories");
    expect(formatCount(2, "search")).toBe("2 searches");
    expect(formatCount(2, "pathway")).toBe("2 pathways");
    expect(formatCount(1200, "gene")).toBe("1,200 genes");
    expect(formatCount(1, "spectrum", "spectra")).toBe("1 spectrum");
    expect(formatCount(2, "spectrum", "spectra")).toBe("2 spectra");
  });
});
