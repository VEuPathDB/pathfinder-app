// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { listStrategiesQueryOptions } from "@strategist/shared/generated/hooks/useListStrategies";
import type { Strategy } from "@strategist/shared";

const fetchSpy = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
  usePathname: () => "/conversation/conv-1",
}));

import { useSessionStore } from "@/state/useSessionStore";
import { EVIDENCE_CARD } from "../content/parts/evidenceCardFixture";
import { StrategyPanel } from "./StrategyPanel";
import { railSourceFixture } from "./railSourceFixture";
import { useOwnerRailSource } from "./useOwnerRailSource";

const STRATEGY: Strategy = {
  id: "conv-1",
  name: "S",
  siteId: "plasmodb",
  recordType: "gene",
  steps: [
    {
      id: "step_1",
      kind: "search",
      displayName: "Genes by taxon",
      searchName: "GenesByTaxon",
      recordType: "gene",
      parameters: {},
      isFiltered: false,
      estimatedSize: 5,
    },
  ],
  rootStepId: "step_1",
  isSaved: false,
  createdAt: "2026-01-01T00:00:00.000Z",
  updatedAt: "2026-01-01T00:00:00.000Z",
};

function renderChecked(check: Parameters<typeof StrategyPanel>[0]["check"]) {
  render(
    <OwnerPanel
      check={check}
      strategy={STRATEGY}
      siteId="plasmodb"
      conversationId="conv-1"
    />,
  );
}

const MATCHED = {
  ...EVIDENCE_CARD,
  steps: EVIDENCE_CARD.steps.map((step) => ({ ...step, drifted: false })),
};

describe("StrategyPanel headline", () => {
  afterEach(() => cleanup());

  it("shows the result count headline", () => {
    renderChecked(null);
    expect(screen.getByTestId("strategy-headline").textContent).toBe("5genes");
    expect(screen.queryByTestId("rail-strategy-footer")).toBeNull();
  });

  it("says the counts match", () => {
    renderChecked({ card: MATCHED, superseded: false });
    expect(screen.getByTestId("strategy-check").textContent).toBe(
      "Checked: every count matches PlasmoDB",
    );
  });

  it("says how many counts changed", () => {
    renderChecked({ card: EVIDENCE_CARD, superseded: false });
    expect(screen.getByTestId("strategy-check").textContent).toBe(
      "1 count changed on PlasmoDB since the build",
    );
  });

  it("says the check is stale", () => {
    renderChecked({ card: MATCHED, superseded: true });
    expect(screen.getByTestId("strategy-check").textContent).toBe(
      "Changed since the last check",
    );
  });

  it("says the site did not answer", () => {
    renderChecked({
      card: { ...MATCHED, siteRead: "not_answered" },
      superseded: false,
    });
    expect(screen.getByTestId("strategy-check").textContent).toBe(
      "PlasmoDB did not answer the check",
    );
  });
});

describe("StrategyPanel (read-only rail)", () => {
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });
  beforeEach(() => {
    fetchSpy.mockClear();
    vi.stubGlobal("fetch", fetchSpy);
    useSessionStore.getState().setPendingUserSubmission(null);
  });

  it("shows empty state when no steps", () => {
    render(
      <OwnerPanel
        check={null}
        strategy={null}
        siteId="plasmodb"
        conversationId="conv-1"
      />,
    );
    expect(screen.getByText(/No strategy built yet/i)).toBeTruthy();
  });

  it("renders the compact step list and no editor link when steps exist", () => {
    render(
      <OwnerPanel
        check={null}
        strategy={STRATEGY}
        siteId="plasmodb"
        conversationId="conv-1"
      />,
    );
    expect(screen.getByTestId("compact-strategy-view")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Open editor" })).toBeNull();
  });

  it("offers Insert saved strategy when there is nothing built yet", () => {
    renderPanel(null);
    expect(screen.getByTestId("rail-strategy-insert-saved")).toBeVisible();
  });

  it("Insert saved strategy asks the chat to start from the picked one", async () => {
    renderPanel(null);
    fireEvent.click(screen.getByTestId("rail-strategy-insert-saved"));
    await userEvent.click(await screen.findByTestId("insert-saved-pick-11"));
    await userEvent.click(screen.getByTestId("insert-saved-confirm"));
    expect(useSessionStore.getState().pendingUserSubmission).toEqual({
      conversationId: "conv-1",
      content: 'Start the strategy from my saved strategy "Alpha set".',
    });
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("Insert saved here asks the chat to combine the picked one with the step", async () => {
    renderPanel(STRATEGY);
    await userEvent.click(screen.getByTestId("compact-step-kebab-step_1"));
    await userEvent.click(
      await screen.findByRole("menuitem", { name: /Insert saved here/ }),
    );
    await userEvent.click(await screen.findByTestId("insert-saved-pick-11"));
    await userEvent.click(screen.getByTestId("insert-saved-confirm"));
    expect(useSessionStore.getState().pendingUserSubmission).toEqual({
      conversationId: "conv-1",
      content: 'Combine my saved strategy "Alpha set" with the step "Genes by taxon".',
    });
    expect(fetchSpy).not.toHaveBeenCalled();
  });
});

const SAVED = {
  id: "saved-a",
  name: "Alpha set",
  siteId: "plasmodb",
  recordType: "transcript",
  isSaved: true,
  wdkStrategyId: 11,
  stepCount: 2,
  createdAt: "2026-01-01T00:00:00Z",
  updatedAt: "2026-01-01T00:00:00Z",
};

function renderPanel(strategy: Strategy | null): void {
  const qc = new QueryClient({
    defaultOptions: {
      queries: { retry: false, staleTime: Infinity, gcTime: Infinity },
    },
  });
  qc.setQueryData(listStrategiesQueryOptions({ siteId: "plasmodb" }).queryKey, [SAVED]);
  render(
    <QueryClientProvider client={qc}>
      <OwnerPanel
        check={null}
        strategy={strategy}
        siteId="plasmodb"
        conversationId="conv-1"
      />
    </QueryClientProvider>,
  );
}

function OwnerPanel({
  strategy,
  siteId,
  conversationId,
  check,
}: {
  strategy: Strategy | null;
  siteId: string;
  conversationId: string;
  check: Parameters<typeof StrategyPanel>[0]["check"];
}) {
  const source = useOwnerRailSource({ conversationId, strategy, siteId });
  return <StrategyPanel source={source} check={check} />;
}

describe("StrategyPanel disconnected steps", () => {
  afterEach(() => cleanup());

  it("removes them through the owner's removal", () => {
    const removeSteps = vi.fn();
    const base = railSourceFixture();
    const owner = base.owner!;
    render(
      <StrategyPanel
        check={null}
        source={railSourceFixture({
          strategy: {
            ...STRATEGY,
            steps: [...STRATEGY.steps, { ...STRATEGY.steps[0]!, id: "step_9" }],
          },
          owner: { ...owner, strategy: { ...owner.strategy, removeSteps } },
        })}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: /Remove all/ }));
    expect(removeSteps).toHaveBeenCalledWith(["step_9"]);
  });
});
