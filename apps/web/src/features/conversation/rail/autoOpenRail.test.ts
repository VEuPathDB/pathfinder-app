import { describe, expect, it } from "vitest";

import { shouldAutoOpenRail } from "./autoOpenRail";

const COMMITTED_CONVERSATION = {
  hasCommittedStrategy: true,
  conversationId: "c1",
  autoOpenedConversation: null,
  autoOpenChecked: null,
};

describe("shouldAutoOpenRail", () => {
  it("opens Strategy when the conversation has a committed strategy", () => {
    expect(shouldAutoOpenRail(COMMITTED_CONVERSATION)).toBe(true);
  });

  it("stays closed until the conversation has a committed strategy", () => {
    expect(
      shouldAutoOpenRail({ ...COMMITTED_CONVERSATION, hasCommittedStrategy: false }),
    ).toBe(false);
  });

  it("opens once per conversation", () => {
    expect(
      shouldAutoOpenRail({ ...COMMITTED_CONVERSATION, autoOpenedConversation: "c1" }),
    ).toBe(false);
    expect(
      shouldAutoOpenRail({ ...COMMITTED_CONVERSATION, autoOpenChecked: "c1" }),
    ).toBe(false);
  });

  it("opens for another conversation with a committed strategy", () => {
    expect(
      shouldAutoOpenRail({
        ...COMMITTED_CONVERSATION,
        autoOpenedConversation: "c0",
        autoOpenChecked: "c0",
      }),
    ).toBe(true);
  });
});
