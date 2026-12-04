// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { Strategy } from "@strategist/shared";
import type { UIMessage } from "ai";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useRightRailStore } from "@/state/useRightRailStore";

import { server } from "../../../../../vitest.msw-setup";

const route = vi.hoisted(() => ({ pathname: "/conversation/conv-1" }));
vi.mock("next/navigation", () => ({
  usePathname: () => route.pathname,
  useRouter: () => ({ push: vi.fn() }),
}));
import {
  ChatHelpersProvider,
  type ChatHelpers,
} from "../../runtime/chatHelpersContext";
import { ReviewPanel } from "./ReviewPanel";
import { useOwnerRailSource } from "../useOwnerRailSource";

const CONVERSATION = "conv-1";
const STRATEGY: Strategy = {
  id: CONVERSATION,
  name: "Transporters",
  siteId: "plasmodb",
  recordType: "transcript",
  steps: [
    {
      id: "s1",
      kind: "search",
      displayName: "Text",
      searchName: "GenesByText",
      recordType: "transcript",
      parameters: {},
      isFiltered: false,
      estimatedSize: 45,
    },
  ],
  rootStepId: "s1",
  isSaved: false,
  createdAt: "2026-01-01T00:00:00.000Z",
  updatedAt: "2026-01-01T00:00:00.000Z",
};
const API = "http://localhost:3000/strategist/api/v1/conversations";

function makeChat(messages: UIMessage[]): ChatHelpers {
  return {
    id: CONVERSATION,
    messages,
    status: "ready",
    error: undefined,
    setMessages: () => {},
    sendMessage: async () => {},
    regenerate: async () => {},
    stop: async () => {},
    addToolResult: async () => {},
    addToolOutput: async () => {},
    addToolApprovalResponse: () => {},
    clearError: () => {},
  };
}

function assistant(parts: UIMessage["parts"]): UIMessage[] {
  return [{ id: "m1", role: "assistant", parts }];
}

function renderPanel(messages: UIMessage[], strategy: Strategy | null = null): void {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <ChatHelpersProvider value={makeChat(messages)}>
        <OwnerPanel strategy={strategy} />
      </ChatHelpersProvider>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  useRightRailStore.setState({ openPanel: "review" });
  window.matchMedia = vi.fn().mockImplementation(() => ({
    matches: true,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  })) as typeof window.matchMedia;
  server.use(
    http.get(`${API}/${CONVERSATION}/tasks`, () => HttpResponse.json({ tasks: [] })),
    http.get(`${API}/${CONVERSATION}/scratchpad/notes`, () => HttpResponse.json([])),
  );
});

afterEach(() => {
  cleanup();
  route.pathname = "/conversation/conv-1";
});

describe("ReviewPanel", () => {
  it("reads no notes or tasks of a conversation not created yet", async () => {
    route.pathname = "/conversation";
    const asked: string[] = [];
    server.use(
      http.get(`${API}/${CONVERSATION}/scratchpad/notes`, ({ request }) => {
        asked.push(request.url);
        return HttpResponse.json([]);
      }),
      http.get(`${API}/${CONVERSATION}/tasks`, ({ request }) => {
        asked.push(request.url);
        return HttpResponse.json({ tasks: [] });
      }),
    );

    renderPanel([]);
    await new Promise((resolve) => setTimeout(resolve, 50));

    expect(asked).toEqual([]);
  });

  it("shows the empty state", () => {
    renderPanel([]);
    expect(screen.getByText("Nothing to review yet")).toBeInTheDocument();
  });

  it("lists recalled memories once", async () => {
    const memory = {
      key: "k1",
      kind: "knowledge",
      name: "Transporter terms",
      summary: "Use transport*",
      createdAt: "2026-11-01T00:00:00Z",
    };
    renderPanel(
      assistant([
        { type: "data-memory-retrieved", data: { memories: [memory] } },
        { type: "data-memory-retrieved", data: { memories: [memory] } },
      ]),
    );

    await userEvent.click(screen.getByRole("button", { name: /Memory/ }));

    expect(screen.getAllByText("Transporter terms")).toHaveLength(1);
  });

  it("shows no percent for a task that reports no progress", async () => {
    server.use(
      http.get(`${API}/${CONVERSATION}/tasks`, () =>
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
    renderPanel([]);

    expect(await screen.findByText("Testing the controls")).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Working now" }).closest("section"),
    ).not.toHaveTextContent("%");
  });

  it("hides Working now when idle", () => {
    renderPanel([], STRATEGY);
    expect(screen.queryByText("Working now")).toBe(null);
    expect(screen.getByTestId("review-verdict")).toHaveTextContent(
      "Built, not checked yet",
    );
  });
});

function OwnerPanel({ strategy }: { strategy: Strategy | null }) {
  const source = useOwnerRailSource({
    conversationId: CONVERSATION,
    strategy,
    siteId: "plasmodb",
  });
  return <ReviewPanel source={source} />;
}
