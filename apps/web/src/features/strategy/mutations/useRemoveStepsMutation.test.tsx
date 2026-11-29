// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import type { ConversationResponse, Strategy } from "@strategist/shared";

const applyOperationEndpoint = vi.hoisted(() => vi.fn());
vi.mock("@strategist/shared/generated/hooks/useApplyOperationEndpoint", () => ({
  applyOperationEndpoint: (...args: unknown[]) => applyOperationEndpoint(...args),
}));

const toastError = vi.hoisted(() => vi.fn());
vi.mock("sonner", () => ({ toast: { error: toastError } }));

import { strategyQueryKey } from "@/lib/api/strategy";
import { useRemoveStepsMutation } from "./useRemoveStepsMutation";

const CONVERSATION = "conv-1";
const SITE = "plasmodb";

function step(id: string): Strategy["steps"][number] {
  return {
    id,
    kind: "search",
    displayName: id,
    searchName: "GenesByText",
    recordType: "transcript",
    parameters: {},
    isFiltered: false,
  };
}

function strategy(ids: string[]): ConversationResponse {
  return {
    id: CONVERSATION,
    name: "kinases",
    siteId: SITE,
    recordType: "transcript",
    rootStepId: "step_root",
    isSaved: false,
    createdAt: "2026-01-01T00:00:00Z",
    updatedAt: "2026-01-01T00:00:00Z",
    steps: ids.map(step),
  };
}

function harness(): {
  client: QueryClient;
  wrapper: (p: { children: ReactNode }) => ReactNode;
} {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
  return { client, wrapper };
}

describe("useRemoveStepsMutation", () => {
  afterEach(() => {
    applyOperationEndpoint.mockReset();
    toastError.mockReset();
  });

  it("deletes each step with its subtree, one after another", async () => {
    applyOperationEndpoint
      .mockResolvedValueOnce(strategy(["step_root", "step_b"]))
      .mockResolvedValueOnce(strategy(["step_root"]));
    const { wrapper } = harness();
    const { result } = renderHook(
      () => useRemoveStepsMutation({ conversationId: CONVERSATION, siteId: SITE }),
      { wrapper },
    );

    result.current.mutate(["step_a", "step_b"]);

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(applyOperationEndpoint.mock.calls).toEqual([
      [
        CONVERSATION,
        { op: { kind: "deleteStep", stepId: "step_a", resolution: "delete-subtree" } },
        { siteId: SITE },
      ],
      [
        CONVERSATION,
        { op: { kind: "deleteStep", stepId: "step_b", resolution: "delete-subtree" } },
        { siteId: SITE },
      ],
    ]);
  });

  it("writes the last answered strategy into the cache the panel reads", async () => {
    applyOperationEndpoint.mockResolvedValueOnce(strategy(["step_root"]));
    const { client, wrapper } = harness();
    const { result } = renderHook(
      () => useRemoveStepsMutation({ conversationId: CONVERSATION, siteId: SITE }),
      { wrapper },
    );

    result.current.mutate(["step_a"]);

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    const cached = client.getQueryData<Strategy>(strategyQueryKey(CONVERSATION));
    expect(cached?.steps.map((s) => s.id)).toEqual(["step_root"]);
  });

  it("reports a refusal through the toast", async () => {
    applyOperationEndpoint.mockRejectedValueOnce(
      new Error("plasmodb is not answering"),
    );
    const { wrapper } = harness();
    const { result } = renderHook(
      () => useRemoveStepsMutation({ conversationId: CONVERSATION, siteId: SITE }),
      { wrapper },
    );

    result.current.mutate(["step_a"]);

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(toastError.mock.calls).toEqual([["plasmodb is not answering"]]);
  });
});
