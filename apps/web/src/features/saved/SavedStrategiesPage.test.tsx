/**
 * @vitest-environment jsdom
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactElement } from "react";
import type { ConversationResponse } from "@strategist/shared/generated/types/ConversationResponse";
import { getSavedStrategyConsumerCountsSuspenseQueryOptions } from "@strategist/shared/generated/hooks/useGetSavedStrategyConsumerCountsSuspense";
import { listStrategiesQueryOptions } from "@strategist/shared/generated/hooks/useListStrategies";

import { SavedStrategiesPage } from "./SavedStrategiesPage";
import { deleteStrategy } from "@strategist/shared/generated/hooks/useDeleteStrategy";
import { beginStrategy } from "@strategist/shared/generated/hooks/useBeginStrategy";
import { toast } from "sonner";
import { chatRoot, chatUrl } from "@/lib/routes";
import { useSessionStore } from "@/state/useSessionStore";

vi.mock("@strategist/shared/generated/hooks/useDeleteStrategy", () => ({
  deleteStrategy: vi.fn(() => Promise.resolve({})),
}));
vi.mock("@strategist/shared/generated/hooks/useBeginStrategy", () => ({
  beginStrategy: vi.fn(() => Promise.resolve({})),
}));
const routerPushMock = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: routerPushMock }) }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
const recordProductEvent = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api/productEvents", () => ({ recordProductEvent }));

const mockDelete = vi.mocked(deleteStrategy);
const mockBegin = vi.mocked(beginStrategy);
const mockToastError = vi.mocked(toast.error);

function begunConversationId(): string {
  const call = mockBegin.mock.calls[0];
  if (call === undefined) throw new Error("begin was never called");
  return call[0];
}

function conv(over: Partial<ConversationResponse>): ConversationResponse {
  return {
    id: "c1",
    name: "Conv",
    siteId: "plasmodb",
    recordType: "transcript",
    createdAt: "2026-01-01T00:00:00Z",
    updatedAt: "2026-01-01T00:00:00Z",
    ...over,
  };
}

function renderPage(
  convs: ConversationResponse[],
  counts: Record<string, number> = {},
): QueryClient {
  const qc = new QueryClient({
    defaultOptions: {
      queries: { retry: false, staleTime: Infinity, gcTime: Infinity },
    },
  });
  qc.setQueryData(listStrategiesQueryOptions({ siteId: "plasmodb" }).queryKey, convs);
  qc.setQueryData(
    getSavedStrategyConsumerCountsSuspenseQueryOptions({ siteId: "plasmodb" }).queryKey,
    { counts },
  );
  const ui: ReactElement = (
    <QueryClientProvider client={qc}>
      <SavedStrategiesPage siteId="plasmodb" />
    </QueryClientProvider>
  );
  render(ui);
  return qc;
}

afterEach(cleanup);
beforeEach(() => {
  mockDelete.mockClear();
  mockBegin.mockClear();
  useSessionStore.getState().setPendingUserSubmission(null);
  mockToastError.mockClear();
  routerPushMock.mockClear();
});

const KINASES = conv({
  id: "k1",
  name: "Kinase sweep",
  isSaved: true,
  wdkStrategyId: 101,
  stepCount: 3,
  estimatedSize: 1234,
  recordType: "transcript",
});
const PHOSPH = conv({
  id: "p1",
  name: "Phosphatase set",
  isSaved: true,
  wdkStrategyId: 202,
  stepCount: 1,
});
const DRAFT = conv({ id: "d1", name: "Unsaved draft", isSaved: false });

describe("SavedStrategiesPage", () => {
  it("lists only saved strategies with their step count, size and record type", async () => {
    renderPage([KINASES, DRAFT, PHOSPH], { "101": 0, "202": 0 });
    const list = await screen.findByTestId("saved-strategies-list");

    const rows = within(list).getAllByRole("listitem");
    expect(rows).toHaveLength(2);

    const kinaseRow = screen.getByTestId("saved-strategy-k1");
    expect(kinaseRow).toHaveTextContent("Kinase sweep");
    expect(kinaseRow).toHaveTextContent("3 steps · 1,234 genes");
    expect(kinaseRow).not.toHaveTextContent("transcript");

    const phosphRow = screen.getByTestId("saved-strategy-p1");
    expect(phosphRow).toHaveTextContent("1 step");

    expect(screen.queryByTestId("saved-strategy-d1")).toBeNull();
  });

  it("says how many other conversations use it and refuses its delete", async () => {
    renderPage([KINASES], { "101": 3 });
    const row = await screen.findByTestId("saved-strategy-k1");
    expect(within(row).getByText("Used in 3 conversations")).toBeVisible();
    const del = screen.getByTestId("saved-strategy-delete-k1");
    expect(del).toBeDisabled();
    expect(del.getAttribute("title")).toBe(
      "Used in 3 conversations; remove it from them before deleting it.",
    );
  });

  it("filters the visible rows by name", async () => {
    renderPage([KINASES, PHOSPH], { "101": 0, "202": 0 });
    await screen.findByTestId("saved-strategies-list");

    await userEvent.type(screen.getByTestId("saved-strategies-filter"), "phosph");

    expect(screen.queryByTestId("saved-strategy-k1")).toBeNull();
    expect(screen.getByTestId("saved-strategy-p1")).toHaveTextContent(
      "Phosphatase set",
    );
  });

  it("shows the empty state when there are no saved strategies", async () => {
    renderPage([DRAFT]);
    const message = await screen.findByText("No saved strategies yet.");
    expect(message.textContent).toBe("No saved strategies yet.");
    expect(screen.queryByTestId("saved-strategies-list")).toBeNull();
  });

  it("points the empty-state chat link at the chat root of the site", async () => {
    renderPage([DRAFT]);
    const link = await screen.findByRole("link", { name: "start a new conversation" });
    expect(link.getAttribute("href")).toBe(chatRoot());
  });

  it("records strategy_opened when the row's site link is followed", async () => {
    renderPage([
      {
        ...KINASES,
        wdkUrl: "https://qa.plasmodb.org/plasmo.qa/app/workspace/strategies/101",
      },
    ]);

    await userEvent.click(
      await screen.findByRole("link", { name: "Open in PlasmoDB" }),
    );

    expect(recordProductEvent).toHaveBeenCalledWith({
      event: "strategy_opened",
      siteId: "plasmodb",
      wdkStrategyId: 101,
      conversationId: "k1",
    });
  });

  it("opens the row's conversation at its chat route", async () => {
    renderPage([KINASES], { "101": 0 });
    await screen.findByTestId("saved-strategy-k1");

    await userEvent.click(screen.getByText("Kinase sweep"));

    expect(routerPushMock.mock.calls).toEqual([[chatUrl("k1")]]);
  });

  it("asks before a delete and says the site loses the strategy too", async () => {
    renderPage([KINASES], { "101": 0 });
    await screen.findByTestId("saved-strategy-k1");

    await userEvent.click(screen.getByTestId("saved-strategy-delete-k1"));

    const dialog = await screen.findByRole("alertdialog");
    expect(within(dialog).getByRole("heading")).toHaveTextContent(
      'Delete "Kinase sweep"?',
    );
    expect(dialog).toHaveTextContent(
      "This also deletes the strategy on PlasmoDB, and Strategist cannot restore it.",
    );
    expect(mockDelete.mock.calls).toEqual([]);
  });

  it("deletes the saved strategy on the site once confirmed", async () => {
    const qc = renderPage([KINASES], { "101": 0 });
    await screen.findByTestId("saved-strategy-k1");

    await userEvent.click(screen.getByTestId("saved-strategy-delete-k1"));
    const dialog = await screen.findByRole("alertdialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "Delete" }));

    await waitFor(() =>
      expect(mockDelete.mock.calls).toEqual([["k1", { deleteFromWdk: true }]]),
    );
    const listKey = listStrategiesQueryOptions({ siteId: "plasmodb" }).queryKey;
    await waitFor(() => expect(qc.getQueryState(listKey)?.isInvalidated).toBe(true));
  });

  it("deletes nothing when the researcher cancels", async () => {
    renderPage([KINASES], { "101": 0 });
    await screen.findByTestId("saved-strategy-k1");

    await userEvent.click(screen.getByTestId("saved-strategy-delete-k1"));
    const dialog = await screen.findByRole("alertdialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));

    await waitFor(() => expect(screen.queryByRole("alertdialog")).toBeNull());
    expect(mockDelete.mock.calls).toEqual([]);
  });

  it("Use in a new conversation asks its chat to start from the saved strategy", async () => {
    const fetchSpy = vi.fn<(url: string, init?: RequestInit) => Promise<Response>>();
    vi.stubGlobal("fetch", fetchSpy);
    renderPage([KINASES], { "101": 0 });
    await screen.findByTestId("saved-strategy-k1");

    await userEvent.click(screen.getByTestId("saved-strategy-use-k1"));

    await waitFor(() => expect(routerPushMock).toHaveBeenCalledTimes(1));
    const conversationId = begunConversationId();
    expect(mockBegin.mock.calls).toEqual([
      [conversationId, { siteId: "plasmodb", seedText: "Kinase sweep" }],
    ]);
    expect(useSessionStore.getState().pendingUserSubmission).toEqual({
      conversationId,
      content: 'Start the strategy from my saved strategy "Kinase sweep".',
    });
    expect(routerPushMock.mock.calls).toEqual([[chatUrl(conversationId)]]);
    expect(fetchSpy.mock.calls.filter(([, init]) => init?.method !== "GET")).toEqual(
      [],
    );
    vi.unstubAllGlobals();
  });

  it("names the saved strategy and the reason when the conversation cannot open", async () => {
    mockBegin.mockRejectedValueOnce(new Error("HTTP 500"));
    renderPage([KINASES], { "101": 0 });
    await screen.findByTestId("saved-strategy-k1");

    await userEvent.click(screen.getByTestId("saved-strategy-use-k1"));

    await waitFor(() => expect(mockToastError).toHaveBeenCalledTimes(1));
    expect(mockToastError.mock.calls[0]?.[0]).toBe(
      'Could not use "Kinase sweep" in a new conversation',
    );
    expect(useSessionStore.getState().pendingUserSubmission).toBeNull();
    expect(routerPushMock.mock.calls).toEqual([]);
  });
});
