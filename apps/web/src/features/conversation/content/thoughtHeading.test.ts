import { describe, expect, it } from "vitest";

import { thoughtHeading } from "./thoughtHeading";

const LUNA = [
  "**Exploring gene sourcing**",
  "",
  "I need to focus on building source genes.",
  "",
  "**Checking the background**",
  "",
  "The site counts transcripts.",
].join("\n");

describe("thoughtHeading", () => {
  it("takes a leading bold line as the title and leaves it out of the body", () => {
    expect(thoughtHeading([LUNA])).toEqual({
      title: "Exploring gene sourcing",
      body: [
        "I need to focus on building source genes.",
        "",
        "**Checking the background**",
        "",
        "The site counts transcripts.",
      ].join("\n"),
    });
  });

  it("titles thinking with no leading title by its first sentence and keeps it whole", () => {
    const claude = "I should read the record types.\n\n**Note** the organism is fixed.";

    expect(thoughtHeading([claude])).toEqual({
      title: "I should read the record types.",
      body: claude,
    });
  });

  it("ends the first sentence at a question or an exclamation mark", () => {
    expect([
      thoughtHeading(["Which organism? The site holds two."]).title,
      thoughtHeading(["Found it! The search takes a stage."]).title,
    ]).toEqual(["Which organism?", "Found it!"]);
  });

  it("cuts a long first sentence to at most 80 characters with an ellipsis", () => {
    const long = `I need ${"to read every parameter of the search ".repeat(4)}first.\nThen I build.`;
    const { title } = thoughtHeading([long]);

    expect([
      title.length <= 80,
      title.endsWith("..."),
      title.startsWith("I need to read every parameter"),
    ]).toEqual([true, true, true]);
  });

  it("keeps the title to the first line when no sentence ends on it", () => {
    expect(thoughtHeading(["Reading the record types\nThen the searches."]).title).toBe(
      "Reading the record types",
    );
  });

  it("reads a line that only starts with bold words as text", () => {
    const summary = "**Note:** the site counts transcripts.";

    expect(thoughtHeading([summary])).toEqual({
      title: "Note: the site counts transcripts.",
      body: summary,
    });
  });

  it("keeps the title of every later summary in the body, once each", () => {
    const later = "**Identifying ortholog patterns**\n\nI need an ortholog pattern.";

    expect(thoughtHeading([LUNA, later]).body.match(/\*\*[^*]+\*\*/g)).toEqual([
      "**Checking the background**",
      "**Identifying ortholog patterns**",
    ]);
  });

  it("takes the next sentence when the first line is only markdown symbols", () => {
    expect(
      thoughtHeading(["---\n\nThe site counts transcripts. Then genes."]).title,
    ).toBe("The site counts transcripts.");
  });

  it("names a thought with no sentence Reasoning", () => {
    expect([thoughtHeading(["***\n---\n`"]).title, thoughtHeading([""])]).toEqual([
      "Reasoning",
      { title: "Reasoning", body: "" },
    ]);
  });
});
