import type { RailSource } from "./railSource";

export function railSourceFixture(overrides: Partial<RailSource> = {}): RailSource {
  return {
    key: "conv-1",
    siteId: "plasmodb",
    strategy: null,
    study: null,
    owner: {
      conversationId: "conv-1",
      strategy: {
        refresh: { run: () => undefined, pending: false },
        removeSteps: () => undefined,
      },
      openStudy: () => undefined,
    },
    ...overrides,
  };
}
