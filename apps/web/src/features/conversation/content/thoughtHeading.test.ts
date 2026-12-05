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

  it("keeps thinking with no leading title whole and untitled", () => {
    const claude = "I should read the record types.\n\n**Note** the organism is fixed.";

    expect(thoughtHeading([claude])).toEqual({ title: null, body: claude });
  });

  it("reads a line that only starts with bold words as text", () => {
    const summary = "**Note:** the site counts transcripts.";

    expect(thoughtHeading([summary])).toEqual({ title: null, body: summary });
  });

  it("keeps the title of every later summary in the body, once each", () => {
    const later = "**Identifying ortholog patterns**\n\nI need an ortholog pattern.";

    expect(thoughtHeading([LUNA, later]).body.match(/\*\*[^*]+\*\*/g)).toEqual([
      "**Checking the background**",
      "**Identifying ortholog patterns**",
    ]);
  });

  it("finds nothing in empty text", () => {
    expect(thoughtHeading([""])).toEqual({ title: null, body: "" });
  });
});
