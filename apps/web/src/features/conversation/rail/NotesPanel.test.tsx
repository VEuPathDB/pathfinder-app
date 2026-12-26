// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { listScratchpadNotesQueryOptions } from "@strategist/shared/generated/hooks/useListScratchpadNotes";
import type { DraftSnapshot, Strategy } from "@strategist/shared";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { UIMessage } from "ai";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { MEMORY_SETTING_QUERY_KEY } from "@/lib/api/memories";
import { useRightRailStore } from "@/state/useRightRailStore";
import { server } from "../../../../vitest.msw-setup";

const route = vi.hoisted(() => ({ pathname: "/conversation/conv-1" }));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
  usePathname: () => route.pathname,
}));

import { NotesPanel } from "./NotesPanel";
import { railSourceFixture } from "./railSourceFixture";
import { useOwnerRailSource } from "./useOwnerRailSource";

const API = "http://localhost:3000/strategist/api/v1/conversations";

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

function OwnerNotes({
  strategy = null,
  conversationId = "conv-1",
}: {
  strategy?: Strategy | null;
  conversationId?: string;
}) {
  const source = useOwnerRailSource({
    conversationId,
    strategy,
    siteId: "plasmodb",
  });
  return <NotesPanel source={source} />;
}

describe("NotesPanel", () => {
  beforeEach(() => {
    useRightRailStore.setState({ openPanel: "notes" });
    server.use(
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

  it("opens Assistant's notes expanded by default", async () => {
    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false, staleTime: Infinity } },
    });
    qc.setQueryData(MEMORY_SETTING_QUERY_KEY, { enabled: true });
    qc.setQueryData(listScratchpadNotesQueryOptions("conv-1").queryKey, []);
    render(
      <QueryClientProvider client={qc}>
        <OwnerNotes />
      </QueryClientProvider>,
    );

    expect(screen.getByRole("button", { name: /^Assistant's notes/ })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
    expect(screen.getByTestId("scratchpad-empty")).toBeVisible();
  });

  it("reads no notes of a conversation not created yet", async () => {
    route.pathname = "/conversation";
    const asked: string[] = [];
    server.use(
      http.get(`${API}/conv-1/scratchpad/notes`, ({ request }) => {
        asked.push(request.url);
        return HttpResponse.json([]);
      }),
    );

    render(<OwnerNotes />);
    await new Promise((resolve) => setTimeout(resolve, 50));

    expect(asked).toEqual([]);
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
      <NotesPanel
        source={railSourceFixture({ strategy: null })}
        messages={draftMsg(uncommitted)}
      />,
    );
    expect(screen.getByTestId("draft-strategy-section")).toHaveTextContent(
      "Drafted kinases",
    );
    expect(screen.queryByText("Checking")).toBeNull();

    rerender(
      <NotesPanel
        source={railSourceFixture({ strategy: STRATEGY })}
        messages={draftMsg(uncommitted)}
        isStreaming
      />,
    );
    expect(screen.getByTestId("draft-strategy-section")).toHaveTextContent("Checking");

    rerender(
      <NotesPanel
        source={railSourceFixture({ strategy: STRATEGY })}
        messages={draftMsg(uncommitted)}
        isStreaming={false}
      />,
    );
    expect(screen.queryByTestId("draft-strategy-section")).toBeNull();

    rerender(
      <NotesPanel
        source={railSourceFixture({ strategy: STRATEGY })}
        messages={draftMsg(committed)}
        isStreaming
      />,
    );
    expect(screen.queryByTestId("draft-strategy-section")).toBeNull();
  });

  it("renders MemoryFold with deduplicated entries, forgotten removals, and strategy links", async () => {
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
      <NotesPanel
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
        <NotesPanel source={railSourceFixture({ strategy: STRATEGY })} messages={[]} />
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
});
