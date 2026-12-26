// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { DraftSnapshot, Strategy } from "@strategist/shared";
import type { UIMessage } from "ai";

import { useRightRailStore } from "@/state/useRightRailStore";
import { useSelectedStepStore } from "@/state/useSelectedStepStore";

const fetchSpy = vi.fn();
const route = vi.hoisted(() => ({ pathname: "/conversation/conv-1" }));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
  usePathname: () => route.pathname,
}));

import { useSessionStore } from "@/state/useSessionStore";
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

describe("StrategyPanel headline", () => {
  afterEach(() => cleanup());

  it("shows the result count headline", () => {
    render(
      <OwnerPanel strategy={STRATEGY} siteId="plasmodb" conversationId="conv-1" />,
    );
    expect(screen.getByTestId("strategy-headline").textContent).toBe("5genes");
    expect(screen.queryByTestId("rail-strategy-footer")).toBeNull();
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
    render(<OwnerPanel strategy={null} siteId="plasmodb" conversationId="conv-1" />);
    expect(screen.getByText(/No strategy built yet/i)).toBeTruthy();
  });

  it("renders the compact step list and no editor link or modal button when steps exist", () => {
    render(
      <OwnerPanel strategy={STRATEGY} siteId="plasmodb" conversationId="conv-1" />,
    );
    expect(screen.getByTestId("compact-strategy-view")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Open editor" })).toBeNull();
    expect(screen.queryByTestId("rail-strategy-horizontal")).toBeNull();
  });

  it("selects and toggles a step in the owner strategy panel", () => {
    useSelectedStepStore.getState().clearStep();
    renderPanel(STRATEGY);

    fireEvent.click(screen.getByTestId("compact-step-select-step_1"));
    expect(useSelectedStepStore.getState()).toMatchObject({
      conversationId: "conv-1",
      stepId: "step_1",
    });

    fireEvent.click(screen.getByTestId("compact-step-select-step_1"));
    expect(useSelectedStepStore.getState()).toMatchObject({
      conversationId: null,
      stepId: null,
    });
  });

  it("supports Ctrl/Cmd multi-select, Shift+click range, and drag-select across steps", () => {
    const multiStrategy: Strategy = {
      ...STRATEGY,
      steps: [
        ...STRATEGY.steps,
        {
          id: "step_2",
          kind: "search",
          displayName: "Signal peptide",
          searchName: "GenesWithSignalPeptide",
          recordType: "gene",
          parameters: {},
          isFiltered: false,
          estimatedSize: 120,
        },
        {
          id: "step_3",
          kind: "combine",
          displayName: "Secreted candidates",
          searchName: "__combine__",
          recordType: "gene",
          parameters: {},
          operator: "INTERSECT",
          primaryInputStepId: "step_1",
          secondaryInputStepId: "step_2",
          isFiltered: false,
          estimatedSize: 40,
        },
      ],
      rootStepId: "step_3",
    };

    useSelectedStepStore.getState().clearStep();
    renderPanel(multiStrategy);

    fireEvent.click(screen.getByTestId("compact-step-select-step_1"));
    fireEvent.click(screen.getByTestId("compact-step-select-step_3"), {
      metaKey: true,
    });
    expect(useSelectedStepStore.getState().stepIds).toEqual(["step_1", "step_3"]);

    fireEvent.click(screen.getByTestId("compact-step-select-step_1"));
    fireEvent.click(screen.getByTestId("compact-step-select-step_3"), {
      shiftKey: true,
    });
    expect(useSelectedStepStore.getState().stepIds).toEqual([
      "step_1",
      "step_2",
      "step_3",
    ]);

    useSelectedStepStore.getState().clearStep();
    fireEvent.pointerDown(screen.getByTestId("compact-step-select-step_2"), {
      button: 0,
    });
    fireEvent.pointerEnter(screen.getByTestId("compact-step-select-step_3"), {
      buttons: 1,
    });
    fireEvent.pointerUp(window);
    fireEvent.click(screen.getByTestId("compact-step-select-step_3"));
    expect(useSelectedStepStore.getState().stepIds).toEqual(["step_2", "step_3"]);
  });
});

function renderPanel(strategy: Strategy | null): void {
  const qc = new QueryClient({
    defaultOptions: {
      queries: { retry: false, staleTime: Infinity, gcTime: Infinity },
    },
  });
  render(
    <QueryClientProvider client={qc}>
      <OwnerPanel strategy={strategy} siteId="plasmodb" conversationId="conv-1" />
    </QueryClientProvider>,
  );
}

function OwnerPanel({
  strategy,
  siteId,
  conversationId,
}: {
  strategy: Strategy | null;
  siteId: string;
  conversationId: string;
}) {
  const source = useOwnerRailSource({ conversationId, strategy, siteId });
  return <StrategyPanel source={source} />;
}

describe("StrategyPanel disconnected steps", () => {
  afterEach(() => cleanup());

  it("removes them through the owner's removal", () => {
    const removeSteps = vi.fn();
    const base = railSourceFixture();
    const owner = base.owner!;
    render(
      <StrategyPanel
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

describe("StrategyPanel consolidated rail sections", () => {
  beforeEach(() => {
    useRightRailStore.setState({ openPanel: "strategy" });
  });

  afterEach(() => {
    cleanup();
    route.pathname = "/conversation/conv-1";
  });

  it("omits Assistant's notes and Memory on owner threads since Notes owns them", () => {
    render(
      <OwnerPanel strategy={STRATEGY} siteId="plasmodb" conversationId="conv-1" />,
    );
    expect(screen.getByTestId("rail-strategy-panel")).toBeVisible();
    expect(screen.queryByRole("button", { name: /^Assistant's notes/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /^Memory/ })).toBeNull();
  });

  it("renders DraftStrategySection while streaming or empty and hides stale drafts when settled", () => {
    const uncommitted: DraftSnapshot = {
      committed: false,
      activeHandle: "d1",
      steps: [
        {
          handle: "d1",
          kind: "leaf",
          label: "Drafted kinases",
          totalCount: 84,
        },
      ],
    };
    const committed: DraftSnapshot = { ...uncommitted, committed: true };
    const draftMsg = (snapshot: DraftSnapshot): UIMessage[] => [
      {
        id: "m1",
        role: "assistant",
        parts: [{ type: "data-draft-snapshot", data: snapshot }],
      },
    ];

    const { rerender } = render(
      <StrategyPanel
        source={railSourceFixture({ strategy: null })}
        messages={draftMsg(uncommitted)}
      />,
    );
    expect(screen.getByTestId("draft-strategy-section")).toHaveTextContent(
      "Drafted kinases",
    );
    expect(screen.queryByText("Checking")).toBeNull();
    expect(screen.queryByText("No strategy built yet")).toBeNull();

    // During streaming, draft stays visible beside committed strategy
    rerender(
      <StrategyPanel
        source={railSourceFixture({ strategy: STRATEGY })}
        messages={draftMsg(uncommitted)}
        isStreaming
      />,
    );
    expect(screen.getByTestId("draft-strategy-section")).toHaveTextContent("Checking");
    expect(screen.getByTestId("rail-strategy-panel")).toBeVisible();

    // Once streaming ends and strategy exists, stale uncommitted draft is hidden
    rerender(
      <StrategyPanel
        source={railSourceFixture({ strategy: STRATEGY })}
        messages={draftMsg(uncommitted)}
        isStreaming={false}
      />,
    );
    expect(screen.queryByTestId("draft-strategy-section")).toBeNull();
    expect(screen.getByTestId("rail-strategy-panel")).toBeVisible();

    // Committed snapshot also stays hidden
    rerender(
      <StrategyPanel
        source={railSourceFixture({ strategy: STRATEGY })}
        messages={draftMsg(committed)}
        isStreaming
      />,
    );
    expect(screen.queryByTestId("draft-strategy-section")).toBeNull();
  });

  it("passes showDetails to CompactStrategyView", () => {
    const detailed: Strategy = {
      ...STRATEGY,
      steps: [
        {
          ...STRATEGY.steps[0]!,
          parameters: { organism: { type: "string", value: "P. falciparum 3D7" } },
          status: "draft",
        },
      ],
    };
    render(<StrategyPanel source={railSourceFixture({ strategy: detailed })} />);
    expect(screen.getByTestId("compact-step-params-step_1")).toHaveTextContent(
      "Organism: P. falciparum 3D7",
    );
    expect(screen.getByTestId("compact-step-status-step_1")).toHaveTextContent("Draft");
  });
});

describe("StrategyPanel (turn time-travel preview)", () => {
  afterEach(() => {
    useRightRailStore.setState({ previewRevision: null });
    cleanup();
  });

  it("renders preview banner, revision steps, and exits preview on Back to latest", async () => {
    useRightRailStore.setState({
      previewRevision: {
        conversationId: "conv-1",
        change: {
          revisionId: 2,
          rootStepId: "rev_s1",
          rows: [],
          headline: [],
          stepsText: "1 strategy step -> 479 genes",
          countText: "479",
          addedText: "+479 genes",
          droppedText: null,
          steps: [
            {
              id: "rev_s1",
              kind: "search",
              searchName: "GenesBySignalP",
              displayName: "SignalP secretory",
              mark: "added",
              estimatedSize: 479,
              parameters: {
                organism: {
                  type: "single-pick-vocabulary",
                  value: "Plasmodium falciparum 3D7",
                },
              },
            },
          ],
        },
      },
    });
    render(<StrategyPanel source={railSourceFixture({ strategy: STRATEGY })} />);

    expect(screen.getByTestId("rail-preview-banner")).toHaveTextContent(
      "1 strategy step -> 479 genes",
    );
    expect(screen.getByTestId("compact-step-row-rev_s1")).toBeInTheDocument();
    expect(screen.getByTestId("compact-step-params-rev_s1")).toHaveTextContent(
      "Organism: Plasmodium falciparum 3D7",
    );
    expect(screen.queryByTestId("compact-step-row-step_1")).toBeNull();

    await userEvent.click(screen.getByRole("button", { name: "Back to latest" }));

    expect(screen.queryByTestId("rail-preview-banner")).toBeNull();
    expect(screen.getByTestId("compact-step-row-step_1")).toBeInTheDocument();
  });
});
