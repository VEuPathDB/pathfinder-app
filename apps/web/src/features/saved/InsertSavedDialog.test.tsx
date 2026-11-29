/**
 * @vitest-environment jsdom
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ConversationResponse } from "@strategist/shared/generated/types/ConversationResponse";
import { listStrategiesQueryOptions } from "@strategist/shared/generated/hooks/useListStrategies";

import { useSessionStore } from "@/state/useSessionStore";
import { InsertSavedDialog } from "./InsertSavedDialog";

const fetchSpy = vi.fn();
const onOpenChange = vi.fn();

function conv(over: Partial<ConversationResponse>): ConversationResponse {
  return {
    id: "x",
    name: "Conv",
    siteId: "plasmodb",
    recordType: "transcript",
    createdAt: "2026-01-01T00:00:00Z",
    updatedAt: "2026-01-01T00:00:00Z",
    ...over,
  };
}

const ELIGIBLE = [
  conv({ id: "a", name: "Alpha set", isSaved: true, wdkStrategyId: 11, stepCount: 2 }),
  conv({ id: "b", name: "Beta set", isSaved: true, wdkStrategyId: 22, stepCount: 1 }),
  conv({ id: "current", name: "Self", isSaved: true, wdkStrategyId: 99 }),
  conv({ id: "n", name: "No WDK", isSaved: true, wdkStrategyId: null }),
  conv({ id: "u", name: "Unsaved", isSaved: false, wdkStrategyId: 33 }),
];

function renderDialog(targetStepName: string | null = "Genes by taxon"): void {
  const qc = new QueryClient({
    defaultOptions: {
      queries: { retry: false, staleTime: Infinity, gcTime: Infinity },
    },
  });
  qc.setQueryData(
    listStrategiesQueryOptions({ siteId: "plasmodb" }).queryKey,
    ELIGIBLE,
  );
  render(
    <QueryClientProvider client={qc}>
      <InsertSavedDialog
        open
        onOpenChange={onOpenChange}
        conversationId="current"
        siteId="plasmodb"
        targetStepName={targetStepName}
      />
    </QueryClientProvider>,
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
beforeEach(() => {
  fetchSpy.mockClear();
  onOpenChange.mockClear();
  vi.stubGlobal("fetch", fetchSpy);
  useSessionStore.getState().setPendingUserSubmission(null);
});

describe("InsertSavedDialog", () => {
  it("lists only eligible saved strategies, sorted by name", async () => {
    renderDialog();
    const picks = await screen.findAllByTestId(/^insert-saved-pick-/);
    expect(picks.map((p) => p.getAttribute("data-testid"))).toEqual([
      "insert-saved-pick-11",
      "insert-saved-pick-22",
    ]);
    expect(within(picks[0]!).getByText("Alpha set")).toBeVisible();
    expect(within(picks[0]!).getByText("2 steps")).toBeVisible();
  });

  it("keeps Insert disabled until a strategy is picked", async () => {
    renderDialog();
    const confirm = await screen.findByTestId("insert-saved-confirm");
    expect(confirm).toBeDisabled();

    await userEvent.click(screen.getByTestId("insert-saved-pick-11"));
    expect(confirm).toBeEnabled();
  });

  it("filters the pick list by name", async () => {
    renderDialog();
    await screen.findByTestId("insert-saved-pick-11");

    await userEvent.type(
      screen.getByPlaceholderText("Filter saved strategies..."),
      "beta",
    );

    const picks = screen.getAllByTestId(/^insert-saved-pick-/);
    expect(picks.map((p) => p.getAttribute("data-testid"))).toEqual([
      "insert-saved-pick-22",
    ]);
  });

  it("asks the chat to combine the picked strategy with the step, and writes nothing", async () => {
    renderDialog("Genes by taxon");
    await userEvent.click(await screen.findByTestId("insert-saved-pick-22"));
    await userEvent.click(screen.getByTestId("insert-saved-confirm"));

    expect(useSessionStore.getState().pendingUserSubmission).toEqual({
      conversationId: "current",
      content: 'Combine my saved strategy "Beta set" with the step "Genes by taxon".',
    });
    expect(onOpenChange).toHaveBeenCalledWith(false);
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("asks the chat to start the strategy from the picked one when nothing is built", async () => {
    renderDialog(null);
    await userEvent.click(await screen.findByTestId("insert-saved-pick-11"));
    await userEvent.click(screen.getByTestId("insert-saved-confirm"));

    expect(useSessionStore.getState().pendingUserSubmission).toEqual({
      conversationId: "current",
      content: 'Start the strategy from my saved strategy "Alpha set".',
    });
    expect(fetchSpy).not.toHaveBeenCalled();
  });
});
