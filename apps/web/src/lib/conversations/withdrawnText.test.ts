import { describe, expect, it } from "vitest";

import { isWithdrawnText, shownTexts } from "./withdrawnText";

const WITHDRAWN = { strategist: { withdrawn: true }, pydantic_ai: { id: "msg_1" } };

describe("a withdrawn text part", () => {
  it("is named by the mark the runtime puts on its end", () => {
    expect([
      isWithdrawnText(WITHDRAWN),
      isWithdrawnText({ pydantic_ai: { id: "msg_1" } }),
      isWithdrawnText(undefined),
    ]).toEqual([true, false, false]);
  });

  it("is left out of the text a reader is shown", () => {
    expect(
      shownTexts([
        { type: "text", text: "Let me check.", providerMetadata: WITHDRAWN },
        { type: "reasoning", text: "thinking" },
        { type: "text", text: "The step keeps 479 genes." },
      ]),
    ).toEqual(["The step keeps 479 genes."]);
  });
});
