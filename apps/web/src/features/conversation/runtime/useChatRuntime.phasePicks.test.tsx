/**
 * @vitest-environment jsdom
 */
import { listModelsQueryOptions } from "@strategist/shared/generated/hooks/useListModels";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ModelListResponse } from "@strategist/shared/generated/types/ModelListResponse";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  OPENAI_STANDARD,
  OPENAI_FLAGSHIP,
  OPENAI_SMALL,
} from "@/lib/models/__fixtures__/models";
import { useSettingsStore } from "@/state/useSettingsStore";

import { useChatRuntime } from "./useChatRuntime";

const CONVERSATION_ID = "44444444-5555-4666-8777-888888888888";

function readBody(init: RequestInit | undefined): Record<string, unknown> {
  return JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
}

const RETIRED = "openai:gpt-6-sol";

const CATALOG: ModelListResponse = {
  models: [OPENAI_SMALL, OPENAI_STANDARD, OPENAI_FLAGSHIP].map((model) => ({
    id: model.id,
    name: model.name,
    modelName: model.modelName,
    provider: "openai",
    rank: "standard",
  })),
  defaultProvider: "openai",
  defaultTier: "balanced",
  phaseDefaults: {},
};

/** Answer the calls a send makes, and record the chat bodies. */
function stubSendFetch(): Record<string, unknown>[] {
  const chat: Record<string, unknown>[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input instanceof Request ? input.url : input);
      if (url.includes("/api/v1/chat")) {
        chat.push(readBody(init));
        return Promise.resolve(
          new Response(new ReadableStream<Uint8Array>({ start: (c) => c.close() }), {
            status: 200,
            headers: {
              "content-type": "text/event-stream",
              "x-vercel-ai-ui-message-stream": "v1",
            },
          }),
        );
      }
      return Promise.resolve(
        new Response(
          JSON.stringify({ conversationId: CONVERSATION_ID, isNew: false, name: "" }),
          { status: 200, headers: { "content-type": "application/json" } },
        ),
      );
    }),
  );
  return chat;
}

beforeEach(() => {
  sessionStorage.clear();
  useSettingsStore.getState().resetToDefaults();
});

describe("the phase picks a turn carries", () => {
  it("sends no stored pick of a model the catalog no longer lists", async () => {
    window.localStorage.setItem(
      "strategist-settings-20260625",
      JSON.stringify({
        state: {
          phaseModels: { explore: RETIRED },
          phaseReasoning: { explore: "high" },
        },
        version: 0,
      }),
    );
    await useSettingsStore.persist.rehydrate();
    const chat = stubSendFetch();

    const client = new QueryClient();
    client.setQueryData(listModelsQueryOptions().queryKey, CATALOG);
    const { result } = renderHook(
      () => useChatRuntime({ conversationId: CONVERSATION_ID }),
      {
        wrapper: ({ children }: { children: ReactNode }) => (
          <QueryClientProvider client={client}>{children}</QueryClientProvider>
        ),
      },
    );
    await act(async () => {
      void result.current.chat.sendMessage({ text: "kinases in P. falciparum" });
    });
    await waitFor(() => {
      expect(result.current.chat.status).not.toBe("submitted");
    });

    expect([chat[0]?.["phaseModels"], chat[0]?.["phaseReasoning"]]).toEqual([
      undefined,
      undefined,
    ]);
    expect(useSettingsStore.getState().phaseModels).toEqual({});
  });

  it("sends no stored pick for a role the assistant does not run", async () => {
    window.localStorage.setItem(
      "strategist-settings-20260625",
      JSON.stringify({
        state: {
          phaseModels: { lead: OPENAI_FLAGSHIP.id, explore: OPENAI_STANDARD.id },
          phaseReasoning: { lead: "high", explore: "low" },
        },
        version: 0,
      }),
    );
    await useSettingsStore.persist.rehydrate();
    const chat = stubSendFetch();

    const { result } = renderHook(() =>
      useChatRuntime({ conversationId: CONVERSATION_ID }),
    );
    await act(async () => {
      void result.current.chat.sendMessage({ text: "kinases in P. falciparum" });
    });
    await waitFor(() => {
      expect(result.current.chat.status).not.toBe("submitted");
    });

    expect(chat[0]?.["phaseModels"]).toEqual({ explore: OPENAI_STANDARD.id });
    expect(chat[0]?.["phaseReasoning"]).toEqual({ explore: "low" });
  });
});
