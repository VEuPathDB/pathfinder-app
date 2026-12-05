/**
 * @vitest-environment jsdom
 */
import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import {
  AssistantRuntimeProvider,
  ThreadPrimitive,
  useExternalStoreRuntime,
} from "@assistant-ui/react";
import type { ThreadMessageLike } from "@assistant-ui/react";

vi.mock("sonner", () => ({
  toast: { error: vi.fn(), success: vi.fn(), message: vi.fn() },
  Toaster: () => null,
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  usePathname: () => "/conversation/conv-1",
}));

import { ReadOnlyThreadProvider } from "../../readOnlyThread";
import { ChatHelpersProvider } from "../../runtime/chatHelpersContext";
import { AssistantMessage, UserMessage } from "../MessageRenderer";
import { chatHelpersFor } from "./threadFixture";

type Content = Exclude<ThreadMessageLike["content"], string>;

const FILE_URL = "https://qa.plasmodb.org/plasmo.qa/service/temporary-results/abc";

function Thread({
  content,
  readOnly = false,
}: {
  content: Content;
  readOnly?: boolean;
}) {
  const runtime = useExternalStoreRuntime<ThreadMessageLike>({
    messages: [{ role: "assistant", content }],
    isRunning: false,
    convertMessage: (message) => message,
    onNew: async () => undefined,
  });
  return (
    <AssistantRuntimeProvider runtime={runtime}>
      <ChatHelpersProvider value={chatHelpersFor([])}>
        <ReadOnlyThreadProvider value={readOnly}>
          <ThreadPrimitive.Messages components={{ AssistantMessage, UserMessage }} />
        </ReadOnlyThreadProvider>
      </ChatHelpersProvider>
    </AssistantRuntimeProvider>
  );
}

describe("FileDownload", () => {
  it("draws a file the turn made as a download where it was made", () => {
    render(
      <Thread
        content={[
          { type: "text", text: "Here is the table." },
          { type: "file", data: FILE_URL, mimeType: "text/csv" },
          { type: "text", text: "It holds every gene." },
        ]}
      />,
    );

    const link = screen.getByRole("link", { name: "Download the CSV file" });
    const after = screen.getByText("It holds every gene.");
    expect([
      link.getAttribute("href"),
      link.compareDocumentPosition(after),
      screen.getByText("Here is the table.").compareDocumentPosition(link),
    ]).toEqual([
      FILE_URL,
      Node.DOCUMENT_POSITION_FOLLOWING,
      Node.DOCUMENT_POSITION_FOLLOWING,
    ]);
  });

  it("names a tab-separated file as a TSV file", () => {
    render(
      <Thread
        content={[
          { type: "file", data: FILE_URL, mimeType: "text/tab-separated-values" },
        ]}
      />,
    );

    expect(screen.getByRole("link", { name: "Download the TSV file" })).toHaveAttribute(
      "href",
      FILE_URL,
    );
  });

  it("shows a viewer of a share no download the viewer cannot open", () => {
    render(
      <Thread
        content={[
          { type: "text", text: "Here is the table." },
          { type: "file", data: FILE_URL, mimeType: "text/csv" },
        ]}
        readOnly
      />,
    );

    expect(screen.getByText("Here is the table.")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Download the CSV file" })).toBeNull();
  });
});
