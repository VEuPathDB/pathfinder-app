/**
 * @vitest-environment jsdom
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, renderHook, waitFor } from "@testing-library/react";

import { conversationCursors } from "../api/assistantClient";

import { useChatRuntime } from "./useChatRuntime";

vi.mock("sonner", () => ({ toast: { error: vi.fn() } }));

const MESSAGE_ID = "66666666-7777-4888-8999-bbbbbbbbbbbb";
const CALL_ID = "mock_clear_strategy_1";

function frame(eventId: number, payload: unknown): string {
  return `id: ${String(eventId)}\ndata: ${JSON.stringify(payload)}\n\n`;
}

const ASKS = [
  frame(1, { type: "start", messageId: MESSAGE_ID }),
  frame(2, { type: "start-step" }),
  frame(3, {
    type: "tool-input-available",
    toolCallId: CALL_ID,
    toolName: "clear_strategy",
    input: { confirm: true },
  }),
  frame(4, { type: "tool-approval-request", approvalId: CALL_ID, toolCallId: CALL_ID }),
];

const ENDS = [
  frame(5, {
    type: "data-strategy-change",
    data: {
      revisionId: 1,
      rows: [
        {
          kind: "removed",
          step: "Signal peptide",
          verb: "Removed",
          text: "Signal peptide",
        },
      ],
      headline: [{ kind: "removed", verb: "Removed", rest: "Signal peptide" }],
    },
  }),
  frame(6, { type: "finish", finishReason: "other" }),
  `id: 7\ndata: [DONE]\n\n`,
];

const RESUMED = [
  frame(8, { type: "start", messageId: MESSAGE_ID }),
  frame(9, { type: "tool-output-available", toolCallId: CALL_ID, output: {} }),
  frame(10, { type: "finish", finishReason: "stop" }),
  `id: 11\ndata: [DONE]\n\n`,
].join("");

const HEADERS = {
  "content-type": "text/event-stream",
  "x-vercel-ai-ui-message-stream": "v1",
};

const PROPOSAL_ID = "66666666-7777-4888-8999-cccccccccccc";

const PROPOSAL_TURN = [
  frame(1, { type: "start", messageId: PROPOSAL_ID }),
  frame(2, { type: "text-start", id: "p" }),
  frame(3, { type: "text-delta", id: "p", delta: "A proposal." }),
  frame(4, { type: "text-end", id: "p" }),
  frame(5, { type: "finish", finishReason: "other" }),
  `id: 6\ndata: [DONE]\n\n`,
].join("");

function stubFetch(
  conversationId: string,
  released: Promise<void>,
  followed: Promise<void> = Promise.resolve(),
): string[] {
  const chats: string[] = [];
  const encoder = new TextEncoder();
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input instanceof Request ? input.url : input);
      if (url.includes("/events")) {
        if (!url.endsWith("after=0")) {
          return Promise.resolve(new Response(null, { status: 204 }));
        }
        return followed.then(
          () => new Response(encoder.encode(PROPOSAL_TURN), { headers: HEADERS }),
        );
      }
      if (url.includes("/api/v1/chat")) {
        chats.push(String(init?.body ?? ""));
        if (chats.length > 1) {
          return Promise.resolve(
            new Response(encoder.encode(RESUMED), { headers: HEADERS }),
          );
        }
        const body = new ReadableStream<Uint8Array>({
          async start(controller) {
            for (const part of ASKS) controller.enqueue(encoder.encode(part));
            await released;
            for (const part of ENDS) controller.enqueue(encoder.encode(part));
            controller.close();
          },
        });
        return Promise.resolve(new Response(body, { headers: HEADERS }));
      }
      return Promise.resolve(
        new Response(JSON.stringify({ conversationId, isNew: false, name: "Clear" }), {
          status: 200,
          headers: { "content-type": "application/json" },
        }),
      );
    }),
  );
  return chats;
}

function approvalState(parts: { type: string; state?: string }[]): string | undefined {
  return parts.find((part) => part.type === "tool-clear_strategy")?.state;
}

beforeEach(() => {
  sessionStorage.clear();
});

describe("useChatRuntime with an approval answered while its turn still streams", () => {
  it("sends the approval once the turn that asked for it ends", async () => {
    const conversationId = crypto.randomUUID();
    let release = () => {};
    const released = new Promise<void>((resolve) => {
      release = resolve;
    });
    const chats = stubFetch(conversationId, released);
    const { result } = renderHook(() => useChatRuntime({ conversationId }));

    await act(async () => {
      void result.current.chat.sendMessage({ text: "/clear" });
    });
    await waitFor(() => {
      expect(approvalState(result.current.chat.messages.at(-1)?.parts ?? [])).toBe(
        "approval-requested",
      );
    });
    expect(result.current.chat.status).toBe("streaming");

    await act(async () => {
      await result.current.chat.addToolApprovalResponse({
        id: CALL_ID,
        approved: true,
      });
    });
    await act(async () => {
      release();
    });

    await waitFor(() => {
      expect(chats).toHaveLength(2);
    });
  });
});

describe("useChatRuntime while a follow reads the thread", () => {
  it("runs the thread until the read ends, so a send waits for it", async () => {
    const conversationId = crypto.randomUUID();
    conversationCursors.writeOpenMessage(conversationId, {
      messageId: PROPOSAL_ID,
      after: 0,
    });
    let follow = () => {};
    const followed = new Promise<void>((resolve) => {
      follow = resolve;
    });
    stubFetch(conversationId, Promise.resolve(), followed);
    const { result } = renderHook(() => useChatRuntime({ conversationId }));

    await waitFor(() => {
      expect(result.current.runtime.thread.getState().isRunning).toBe(true);
    });
    expect(result.current.chat.status).toBe("ready");

    await act(async () => {
      follow();
    });

    await waitFor(() => {
      expect(result.current.runtime.thread.getState().isRunning).toBe(false);
    });
  });
});
