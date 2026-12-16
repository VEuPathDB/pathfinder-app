/**
 * @vitest-environment jsdom
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import {
  AssistantRuntimeProvider,
  ThreadPrimitive,
  useExternalStoreRuntime,
} from "@assistant-ui/react";
import type { ThreadMessageLike } from "@assistant-ui/react";

import { useSelectedStepStore } from "@/state/useSelectedStepStore";

import { ChatHelpersProvider, type ChatHelpers } from "../runtime/chatHelpersContext";
import { AssistantMessage, UserMessage } from "./MessageRenderer";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  usePathname: () => "/conversation/conv-1",
}));

const STUB_CHAT = { messages: [], status: "ready" } as unknown as ChatHelpers;
const SEQUENCE =
  "MPENNEHLTFLYAAITIIGLLMVENMFVHCSHSHHHHDKEINTLEEAHHHEVIETEKNENELVEEDDFNQHHFESLKDLKNPFQIGILLGALSLHSLLEGLDNHCNSTPIATVGLFMHKMTDSLSAGLALSKGTMSKGTALKFLFAFCCVTPLFMCIGASIRTYIDKTFLEPLLKGLSLGSLLYVIFFENIATKLHGKSVTKKLLFTLIGLLLGSFFIIKTHGQH";
const MESSAGE = `BLAST this protein.\n\n>query\n${SEQUENCE}`;

function Thread({ messages }: { messages: ThreadMessageLike[] }) {
  const runtime = useExternalStoreRuntime<ThreadMessageLike>({
    messages,
    convertMessage: (message) => message,
    onNew: async () => undefined,
  });
  return (
    <AssistantRuntimeProvider runtime={runtime}>
      <ChatHelpersProvider value={STUB_CHAT}>
        <ThreadPrimitive.Messages components={{ AssistantMessage, UserMessage }} />
      </ChatHelpersProvider>
    </AssistantRuntimeProvider>
  );
}

describe("a researcher's message", () => {
  beforeEach(() => {
    cleanup();
    useSelectedStepStore.setState({ submittedByMessageId: {} });
    useSelectedStepStore.getState().clearStep();
  });

  it("shows a pasted FASTA record as typed, wrapping the sequence", async () => {
    render(<Thread messages={[{ role: "user", content: MESSAGE }]} />);

    const text = await screen.findByText(/BLAST this protein\./);
    expect(text.textContent).toBe(MESSAGE);
    expect(text).toHaveClass("whitespace-pre-wrap", "break-words");
    expect(document.querySelector("blockquote")).toBeNull();
  });

  it("renders persisted focused-step pills above the user message bubble", async () => {
    render(
      <Thread
        messages={[
          {
            id: "u-persisted",
            role: "user",
            content: [
              { type: "text", text: "What are these steps?" },
              {
                type: "data",
                name: "focused-steps",
                data: {
                  steps: [
                    { stepId: "s1", label: "Signal peptide", subtreeCount: 1 },
                    { stepId: "c1", label: "Secreted candidates", subtreeCount: 3 },
                  ],
                },
              },
            ],
          },
        ]}
      />,
    );

    const pills = await screen.findAllByTestId("user-focused-step-pill");
    expect(pills.map((el) => el.textContent)).toEqual([
      "Signal peptide",
      "Secreted candidates(3 steps)",
    ]);
  });

  it("shows live-submitted focused-step pills from the store before reload", async () => {
    useSelectedStepStore
      .getState()
      .recordSubmitted("u-live", [
        { stepId: "s2", label: "gametocyte DE", subtreeCount: 1 },
      ]);
    render(
      <Thread
        messages={[{ id: "u-live", role: "user", content: "Explain this step" }]}
      />,
    );

    const pill = await screen.findByTestId("user-focused-step-pill");
    expect(pill).toHaveTextContent("gametocyte DE");
  });
});

describe("an assistant reply", () => {
  it("breaks a word longer than the reply's width", async () => {
    render(
      <Thread
        messages={[
          { role: "user", content: "hi" },
          { role: "assistant", content: `The hit is ${SEQUENCE}.` },
        ]}
      />,
    );

    const reply = await screen.findByText(/The hit is/);
    expect(reply.closest(".prose")).toHaveClass("break-words");
  });
});
