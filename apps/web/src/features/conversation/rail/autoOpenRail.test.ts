import { describe, expect, it } from "vitest";

import { shouldAutoOpenRail } from "./autoOpenRail";

const FIRST_TURN = {
  hasUserMessage: true,
  conversationId: "c1",
  autoOpenedConversation: null,
  autoOpenChecked: null,
};

describe("shouldAutoOpenRail", () => {
  it("opens Strategy on the conversation's first user message", () => {
    expect(shouldAutoOpenRail(FIRST_TURN)).toBe(true);
  });

  it("waits for the reader to say something", () => {
    expect(shouldAutoOpenRail({ ...FIRST_TURN, hasUserMessage: false })).toBe(false);
  });

  it("opens once per conversation", () => {
    expect(shouldAutoOpenRail({ ...FIRST_TURN, autoOpenedConversation: "c1" })).toBe(
      false,
    );
    expect(shouldAutoOpenRail({ ...FIRST_TURN, autoOpenChecked: "c1" })).toBe(false);
  });

  it("opens for a conversation the reader switched to", () => {
    expect(
      shouldAutoOpenRail({
        ...FIRST_TURN,
        autoOpenedConversation: "c0",
        autoOpenChecked: "c0",
      }),
    ).toBe(true);
  });
});
