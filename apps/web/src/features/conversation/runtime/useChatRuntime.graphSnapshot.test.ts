/**
 * @vitest-environment jsdom
 */
import { useQueryClient } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import { createElement, type ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { strategyQueryKey } from "@/lib/api/strategy";
import {
  useLeftSidebarStore,
  useRightRailStore,
  useSideOrderStore,
} from "@/state/useRightRailStore";

import { LeftSidebarDrawn } from "@/state/useDockLayout";

import { useChatRuntime } from "./useChatRuntime";

const CONVERSATION_ID = "88888888-9999-4aaa-8bbb-cccccccccccc";
const TURN_MESSAGE_ID = "99999999-aaaa-4bbb-8ccc-dddddddddddd";

function frame(eventId: number, payload: unknown): string {
  return `id: ${String(eventId)}\ndata: ${JSON.stringify(payload)}\n\n`;
}

function sseResponse(frames: string[]): Response {
  return new Response(frames.join(""), {
    status: 200,
    headers: {
      "content-type": "text/event-stream",
      "x-vercel-ai-ui-message-stream": "v1",
    },
  });
}

function buildTurn(): Response {
  return sseResponse([
    frame(1, { type: "start", messageId: TURN_MESSAGE_ID }),
    frame(2, {
      type: "data-graph-snapshot",
      data: {
        strategyId: "s1",
        geneCount: 797,
        detachedStepCount: 0,
        nodes: [
          { id: "1", searchName: "GroupsByPhyleticPattern", estimatedSize: 797 },
          { id: "2", searchName: "GroupsBySingleCopy", estimatedSize: 4000 },
        ],
        edges: [],
      },
    }),
    frame(3, { type: "finish", finishReason: "stop" }),
    `id: 4\ndata: [DONE]\n\n`,
  ]);
}

function malformedTurn(): Response {
  return sseResponse([
    frame(1, { type: "start", messageId: TURN_MESSAGE_ID }),
    frame(2, { type: "data-graph-snapshot", data: { invalid: true } }),
    frame(3, { type: "finish", finishReason: "stop" }),
    `id: 4\ndata: [DONE]\n\n`,
  ]);
}

function stubChatFetch(response: Response): void {
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo | URL) => {
      const url = String(input instanceof Request ? input.url : input);
      if (url.includes("/api/v1/chat")) return Promise.resolve(response);
      return Promise.resolve(
        new Response(
          JSON.stringify({ conversationId: CONVERSATION_ID, isNew: false, name: "" }),
          { status: 200, headers: { "content-type": "application/json" } },
        ),
      );
    }),
  );
}

beforeEach(() => {
  useRightRailStore.setState({ openPanel: null, lastSeen: {} });
  useLeftSidebarStore.setState({ collapsed: false, width: 360 });
  useSideOrderStore.setState({ lastOpened: "left" });
  stubChatFetch(buildTurn());
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

function inShell({ children }: { children: ReactNode }) {
  return createElement(LeftSidebarDrawn, { value: true }, children);
}

async function sendBuildTurn(): Promise<{
  strategyInvalidations: ReturnType<typeof vi.spyOn>["mock"]["calls"];
}> {
  const { result } = renderHook(
    () => ({
      ...useChatRuntime({ conversationId: CONVERSATION_ID }),
      queryClient: useQueryClient(),
    }),
    { wrapper: inShell },
  );
  const invalidateSpy = vi.spyOn(result.current.queryClient, "invalidateQueries");
  await act(async () => {
    await result.current.chat.sendMessage({ text: "Build it." });
  });
  await waitFor(() => {
    expect(
      result.current.chat.messages.flatMap((m) => m.parts.map((p) => p.type)),
    ).toContain("data-graph-snapshot");
  });
  const key = JSON.stringify(strategyQueryKey(CONVERSATION_ID));
  return {
    strategyInvalidations: invalidateSpy.mock.calls.filter(
      ([args]) => JSON.stringify(args?.queryKey) === key,
    ),
  };
}

describe("useChatRuntime, a graph snapshot", () => {
  it("refetches the strategy without opening the vertical right rail", async () => {
    window.innerWidth = 1600;
    const { strategyInvalidations } = await sendBuildTurn();

    expect(strategyInvalidations).toHaveLength(2);
    expect(useRightRailStore.getState()).toMatchObject({
      openPanel: null,
      lastSeen: {},
    });
  });

  it("ignores a malformed snapshot without invalidating early or opening the rail", async () => {
    window.innerWidth = 1600;
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    stubChatFetch(malformedTurn());

    const { strategyInvalidations } = await sendBuildTurn();

    expect(warn).toHaveBeenCalledWith(
      "Ignoring malformed data-graph-snapshot",
      expect.anything(),
    );
    expect(strategyInvalidations).toHaveLength(1);
    expect(useRightRailStore.getState()).toMatchObject({
      openPanel: null,
      lastSeen: {},
    });
  });
});
