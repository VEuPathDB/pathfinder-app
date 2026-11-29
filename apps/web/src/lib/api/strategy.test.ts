import { describe, expect, it } from "vitest";
import { QueryClient } from "@tanstack/react-query";
import type { Strategy } from "@strategist/shared";
import { refetchStrategy, strategyQueryKey, writeStrategy } from "./strategy";

const STRATEGY: Strategy = {
  id: "conv-1",
  name: "kinases",
  siteId: "plasmodb",
  recordType: "transcript",
  rootStepId: null,
  isSaved: false,
  steps: [],
  description: null,
  wdkStrategyId: null,
  wdkUrl: null,
  createdAt: "2026-09-23T00:00:00Z",
  updatedAt: "2026-09-23T00:00:00Z",
};

describe("writeStrategy", () => {
  it("stores the strategy the server answered", () => {
    const client = new QueryClient();

    writeStrategy(client, "conv-1", STRATEGY);

    expect(client.getQueryData(strategyQueryKey("conv-1"))).toEqual(STRATEGY);
  });
});

describe("writeStrategy against a read in flight", () => {
  it("keeps the strategy it stores when an older read answers after it", async () => {
    const client = new QueryClient();
    const exported: Strategy = { ...STRATEGY, rootStepId: "step_1" };
    let answerRead: (strategy: Strategy) => void = () => undefined;
    const read = client
      .fetchQuery({
        queryKey: strategyQueryKey("conv-1"),
        queryFn: () =>
          new Promise<Strategy>((resolve) => {
            answerRead = resolve;
          }),
      })
      .catch(() => undefined);

    writeStrategy(client, "conv-1", exported);
    answerRead(STRATEGY);
    await read;

    expect(client.getQueryData(strategyQueryKey("conv-1"))).toEqual(exported);
  });
});

describe("refetchStrategy", () => {
  it("marks that conversation's strategy stale and no other", async () => {
    const client = new QueryClient();
    client.setQueryData(strategyQueryKey("conv-1"), STRATEGY);
    client.setQueryData(strategyQueryKey("conv-2"), { ...STRATEGY, id: "conv-2" });

    await refetchStrategy(client, "conv-1");

    expect(client.getQueryState(strategyQueryKey("conv-1"))?.isInvalidated).toBe(true);
    expect(client.getQueryState(strategyQueryKey("conv-2"))?.isInvalidated).toBe(false);
  });
});
