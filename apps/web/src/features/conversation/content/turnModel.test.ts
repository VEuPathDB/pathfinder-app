import { describe, expect, it } from "vitest";

import { shownProvider, turnModelOf } from "./turnModel";

describe("turnModelOf", () => {
  it("reads the last model the turn named in its status or its usage", () => {
    expect([
      turnModelOf([
        {
          type: "data-turn-status",
          data: { label: "Queued", model: "openai:gpt-6-luna" },
        },
        {
          type: "data",
          name: "lead-usage",
          data: { modelId: "anthropic:claude-fable-5-1", tokens: 1, costUsd: "0" },
        },
      ]),
      turnModelOf([{ type: "data-turn-status", data: { label: "Queued" } }]),
    ]).toEqual(["anthropic:claude-fable-5-1", null]);
  });
});

describe("shownProvider", () => {
  it("names a hosted provider and no local or unknown one", () => {
    expect([
      shownProvider("openai:gpt-6-luna"),
      shownProvider("ollama:llama"),
      shownProvider("mystery"),
      shownProvider(null),
    ]).toEqual(["openai", null, null, null]);
  });
});
