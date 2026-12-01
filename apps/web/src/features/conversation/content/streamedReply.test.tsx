/**
 * @vitest-environment jsdom
 */
import { describe, it, expect, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import {
  AssistantRuntimeProvider,
  ThreadPrimitive,
  useExternalStoreRuntime,
} from "@assistant-ui/react";
import type { ThreadMessageLike } from "@assistant-ui/react";

import { ChatHelpersProvider, type ChatHelpers } from "../runtime/chatHelpersContext";
import { renderChatMarkdown } from "../slash/registryUtils";
import { AssistantMessage, UserMessage } from "./MessageRenderer";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  usePathname: () => "/conversation/conv-1",
}));

const STUB_CHAT = { messages: [], status: "ready" } as unknown as ChatHelpers;
const DRAFT = "Let me look that up first.";
const REPLY = "The signal peptide step keeps 479 genes.";
const WITHDRAWN = { strategist: { withdrawn: true } };

function Thread({
  messages,
  isRunning = false,
}: {
  messages: ThreadMessageLike[];
  isRunning?: boolean;
}) {
  const runtime = useExternalStoreRuntime<ThreadMessageLike>({
    messages,
    isRunning,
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

const WITH_A_DRAFT: ThreadMessageLike[] = [
  { role: "user", content: "Which genes carry a signal peptide?" },
  {
    role: "assistant",
    content: [
      { type: "text", text: DRAFT, providerMetadata: WITHDRAWN },
      { type: "text", text: REPLY },
    ],
  },
];

function replying(text: string): ThreadMessageLike[] {
  return [
    { role: "user", content: "Which genes carry a signal peptide?" },
    { role: "assistant", content: [{ type: "text", text }] },
  ];
}

describe("a streamed reply", () => {
  it("renders nothing of a text part the runtime withdrew", async () => {
    render(<Thread messages={WITH_A_DRAFT} />);

    expect(await screen.findByText(REPLY)).toBeInTheDocument();
    expect(screen.queryByText(DRAFT)).toBeNull();
  });

  it("copies only the text the reader is shown", async () => {
    const writeText = vi.fn(async () => undefined);
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText },
      configurable: true,
    });
    render(<Thread messages={WITH_A_DRAFT} />);

    fireEvent.click(await screen.findByRole("button", { name: "Copy response" }));

    expect(writeText).toHaveBeenCalledWith(REPLY);
  });

  it("is exported without the draft the runtime withdrew", () => {
    const exported = renderChatMarkdown([
      {
        id: "m1",
        role: "assistant",
        parts: [
          { type: "text", text: DRAFT, providerMetadata: WITHDRAWN },
          { type: "text", text: REPLY },
        ],
      },
    ]);

    expect([exported.includes(REPLY), exported.includes(DRAFT)]).toEqual([true, false]);
  });

  it("renders each piece as it arrives", async () => {
    const { rerender } = render(
      <Thread messages={replying("The signal peptide")} isRunning />,
    );
    expect(await screen.findByText("The signal peptide")).toBeInTheDocument();

    rerender(<Thread messages={replying(REPLY)} isRunning />);

    expect(await screen.findByText(REPLY)).toBeInTheDocument();
  });
});
