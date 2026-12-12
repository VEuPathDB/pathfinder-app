// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { listScratchpadNotesQueryOptions } from "@strategist/shared/generated/hooks/useListScratchpadNotes";
import { listStrategiesQueryOptions } from "@strategist/shared/generated/hooks/useListStrategies";
import type { DraftSnapshot, Strategy } from "@strategist/shared";
import type { UIMessage } from "ai";
import { http, HttpResponse } from "msw";

import { MEMORY_SETTING_QUERY_KEY } from "@/lib/api/memories";
import { useRightRailStore } from "@/state/useRightRailStore";
import { server } from "../../../../vitest.msw-setup";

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

const API = "http://localhost:3000/strategist/api/v1/conversations";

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

  it("renders the compact step list and no editor link when steps exist", () => {
    render(
      <OwnerPanel strategy={STRATEGY} siteId="plasmodb" conversationId="conv-1" />,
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
  qc.setQueryData(listScratchpadNotesQueryOptions("conv-1").queryKey, []);
  qc.setQueryData(MEMORY_SETTING_QUERY_KEY, { enabled: true });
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
    server.use(
      http.get(`${API}/conv-1/tasks`, () => HttpResponse.json({ tasks: [] })),
      http.get(`${API}/conv-1/scratchpad/notes`, () => HttpResponse.json([])),
      http.get("http://localhost:3000/strategist/api/v1/me/memory", () =>
        HttpResponse.json({ enabled: true }),
      ),
    );
  });

  afterEach(() => {
    cleanup();
    route.pathname = "/conversation/conv-1";
  });

  it("reads no notes or tasks of a conversation not created yet", async () => {
    route.pathname = "/conversation";
    const asked: string[] = [];
    server.use(
      http.get(`${API}/conv-1/scratchpad/notes`, ({ request }) => {
        asked.push(request.url);
        return HttpResponse.json([]);
      }),
      http.get(`${API}/conv-1/tasks`, ({ request }) => {
        asked.push(request.url);
        return HttpResponse.json({ tasks: [] });
      }),
    );

    render(<OwnerPanel strategy={null} siteId="plasmodb" conversationId="conv-1" />);
    await new Promise((resolve) => setTimeout(resolve, 50));

    expect(asked).toEqual([]);
  });

  it("renders WorkingNow when active tasks exist and hides it when idle", async () => {
    server.use(
      http.get(`${API}/conv-1/tasks`, () =>
        HttpResponse.json({
          tasks: [
            {
              taskId: "11111111-2222-4333-8444-555555555555",
              toolName: "run_control_tests_on_step",
              status: "running",
              estimatedDurationSeconds: 120,
              createdAt: "2026-11-09T00:00:00Z",
              error: null,
              latestPercent: null,
              latestMessage: "Testing the controls",
            },
          ],
        }),
      ),
    );
    render(<OwnerPanel strategy={null} siteId="plasmodb" conversationId="conv-1" />);
    expect(await screen.findByText("Testing the controls")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Working now" })).toBeInTheDocument();
  });

  it("hides Working now when idle", () => {
    render(<OwnerPanel strategy={null} siteId="plasmodb" conversationId="conv-1" />);
    expect(screen.getByText("No strategy built yet")).toBeVisible();
    expect(screen.queryByText("Working now")).toBeNull();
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

  it("renders NotesFold and MemoryFold below the strategy", async () => {
    const memory = {
      key: "k1",
      kind: "knowledge",
      name: "Transporter terms",
      summary: "Use transport*",
      createdAt: "2026-11-01T00:00:00Z",
    };
    const strategyMem = {
      key: "s1",
      kind: "strategy",
      name: "SignalP strategy",
      summary: "Secreted proteins",
      sourceConversationId: "11111111-1111-4111-8111-111111111111",
      createdAt: "2026-11-01T00:00:00Z",
    };
    render(
      <StrategyPanel
        source={railSourceFixture({ strategy: STRATEGY })}
        messages={[
          {
            id: "m1",
            role: "assistant",
            parts: [
              {
                type: "data-memory-retrieved",
                data: { memories: [memory, strategyMem] },
              },
              { type: "data-memory-retrieved", data: { memories: [memory] } },
              {
                type: "data-memory-saved",
                data: {
                  key: "pref:org",
                  kind: "preference",
                  name: "Default organism",
                  summary: "3D7",
                  action: "saved",
                },
              },
              {
                type: "data-memory-saved",
                data: {
                  key: "k1",
                  kind: "knowledge",
                  name: "Transporter terms",
                  summary: "Use transport*",
                  action: "forgotten",
                },
              },
            ],
          },
        ]}
      />,
    );

    expect(
      screen.getByRole("button", { name: /^Assistant's notes/ }),
    ).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /^Memory/ }));
    expect(screen.queryByText("Transporter terms")).toBeNull();
    expect(screen.getByText("Default organism")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "SignalP strategy" })).toHaveAttribute(
      "href",
      "/conversation/11111111-1111-4111-8111-111111111111",
    );
  });

  it("shows off status and Settings link in MemoryFold when memory is disabled", async () => {
    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false, staleTime: Infinity } },
    });
    qc.setQueryData(MEMORY_SETTING_QUERY_KEY, { enabled: false });
    qc.setQueryData(listScratchpadNotesQueryOptions("conv-1").queryKey, []);
    render(
      <QueryClientProvider client={qc}>
        <StrategyPanel
          source={railSourceFixture({ strategy: STRATEGY })}
          messages={[]}
        />
      </QueryClientProvider>,
    );
    const toggle = screen.getByRole("button", { name: /^Memory/ });
    expect(toggle).toHaveTextContent("off");
    await userEvent.click(toggle);
    expect(screen.getByText("Memory is turned off.")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Turn on in Settings" }),
    ).toBeInTheDocument();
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
          stepsText: "1 step -> 479 genes",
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
      "1 step -> 479 genes",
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
