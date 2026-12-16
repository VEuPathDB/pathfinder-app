/**
 * @vitest-environment jsdom
 */
import { afterEach, describe, it, expect, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { AssistantRuntimeProvider, useLocalRuntime } from "@assistant-ui/react";
import { THREAD_COLUMN } from "@/components/ai-elements/rhythm";
import { http } from "msw";
import type { ReactNode } from "react";

vi.mock("next/navigation", () => ({
  usePathname: () => "/conversation/c1",
  useRouter: () => ({ push: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
}));

import { server } from "../../../vitest.msw-setup";
import { authStatusOptions } from "@/lib/api/veupathdb-auth";
import { createTestWrapper } from "@/lib/query/testing";
import { useSessionStore } from "@/state/useSessionStore";
import { ChatThread } from "./ChatThread";
import { ChatHelpersProvider, type ChatHelpers } from "./runtime/chatHelpersContext";

const STUB_CHAT = { messages: [], status: "ready" } as unknown as ChatHelpers;

const appended: string[] = [];

function StubRuntimeProvider({ children }: { children: ReactNode }) {
  const runtime = useLocalRuntime({
    async run({ messages }) {
      const last = messages.at(-1);
      for (const part of last?.content ?? []) {
        if (part.type === "text") appended.push(part.text);
      }
      return { content: [] };
    },
  });
  return (
    <AssistantRuntimeProvider runtime={runtime}>
      <ChatHelpersProvider value={STUB_CHAT}>{children}</ChatHelpersProvider>
    </AssistantRuntimeProvider>
  );
}

function renderSignedInThread(conversationId: string) {
  server.use(
    http.post("http://localhost:3000/strategist/api/v1/chat", () => new Response(null)),
  );

  const { queryClient, Wrapper } = createTestWrapper();
  queryClient.setQueryData(
    authStatusOptions(useSessionStore.getState().selectedSite).queryKey,
    { signedIn: true },
  );

  render(
    <StubRuntimeProvider>
      <ChatThread conversationId={conversationId} assistantId="strategist" />
    </StubRuntimeProvider>,
    { wrapper: Wrapper },
  );
}

function sendFromComposer(text: string) {
  fireEvent.change(screen.getByPlaceholderText(/ask about strategies/i), {
    target: { value: text },
  });
  fireEvent.click(screen.getByRole("button", { name: /send/i }));
}

describe("ChatThread", () => {
  afterEach(() => {
    appended.length = 0;
    useSessionStore.getState().setPendingUserSubmission(null);
    window.history.replaceState(null, "", "/");
  });

  it("renders the thread root and composer with a textarea + send button", () => {
    renderSignedInThread("c1");

    expect(screen.getByPlaceholderText(/ask about strategies/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /send/i })).toBeInTheDocument();
  });

  it("puts the messages and the composer in one centered column", () => {
    renderSignedInThread("c1");

    const column = THREAD_COLUMN.split(" ");
    expect([
      screen.getByTestId("thread-messages").className.split(" "),
      screen.getByTestId("message-composer").className.split(" "),
    ]).toEqual([expect.arrayContaining(column), expect.arrayContaining(column)]);
  });

  it("pins the scroll control above the composer, outside the scrolling thread", () => {
    renderSignedInThread("c1");

    const viewport = screen.getByRole("log");
    const control = screen.getByRole("button", {
      name: "Scroll to the latest message",
    });
    expect(viewport.className).toContain("overflow-y-auto");
    expect(viewport.contains(control)).toBe(false);
    expect(screen.getByTestId("conversation-scroll-rail").contains(control)).toBe(true);
  });

  it("appends a pending submission to the thread and clears it", async () => {
    useSessionStore.getState().setPendingUserSubmission({
      conversationId: "c1",
      content: "narrow it to kinases",
    });

    renderSignedInThread("c1");

    await waitFor(() => {
      expect(appended).toEqual(["narrow it to kinases"]);
    });
    expect(useSessionStore.getState().pendingUserSubmission).toBeNull();
  });

  it("appends the same text again when it is submitted again", async () => {
    renderSignedInThread("c1");
    const submit = () =>
      act(() => {
        useSessionStore.getState().setPendingUserSubmission({
          conversationId: "c1",
          content: "Add the genes of my subset as a step of my strategy.",
        });
      });

    submit();
    await waitFor(() => {
      expect(useSessionStore.getState().pendingUserSubmission).toBeNull();
    });
    submit();

    await waitFor(() => {
      expect(appended).toEqual([
        "Add the genes of my subset as a step of my strategy.",
        "Add the genes of my subset as a step of my strategy.",
      ]);
    });
    expect(useSessionStore.getState().pendingUserSubmission).toBeNull();
  });

  it("replaces the url with the conversation's chat url when a run starts", async () => {
    renderSignedInThread("c1");
    expect(window.location.pathname).toBe("/");

    sendFromComposer("list kinases");

    await waitFor(() => {
      expect(window.location.pathname).toBe("/strategist/conversation/c1");
    });
  });

  it("keeps a deeper route of the same conversation when a run starts", async () => {
    const studyRoute = "/strategist/conversation/c1/study";
    window.history.replaceState(null, "", studyRoute);
    renderSignedInThread("c1");

    sendFromComposer("list kinases");

    await waitFor(() => {
      expect(appended).toEqual(["list kinases"]);
    });
    expect(window.location.pathname).toBe(studyRoute);
  });
});
