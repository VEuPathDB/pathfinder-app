/**
 * @vitest-environment jsdom
 */
import { describe, expect, it, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import {
  AssistantRuntimeProvider,
  ThreadPrimitive,
  useExternalStoreRuntime,
} from "@assistant-ui/react";
import type { ThreadMessageLike } from "@assistant-ui/react";
import type { GenePreview, PreviewGene } from "@strategist/shared";

vi.mock("sonner", () => ({
  toast: { error: vi.fn(), success: vi.fn(), message: vi.fn() },
  Toaster: () => null,
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  usePathname: () => "/conversation/conv-1",
}));

import { ChatHelpersProvider } from "../../runtime/chatHelpersContext";
import { AssistantMessage, UserMessage } from "../MessageRenderer";
import { chatHelpersFor } from "./threadFixture";

type Content = Exclude<ThreadMessageLike["content"], string>;

const URL =
  "https://qa.plasmodb.org/plasmo.qa/app/workspace/strategies/42/9001/summary:_default";
const REPLY = { type: "text" as const, text: "I kept the secreted proteins." };

function genes(count: number): PreviewGene[] {
  return Array.from({ length: count }, (_, index) => ({
    recordId: `PF3D7_${String(index).padStart(7, "0")}`,
    product: "erythrocyte membrane protein 1",
    organism: "Plasmodium falciparum 3D7",
  }));
}

function preview(data: GenePreview) {
  return { type: "data-gene-preview" as const, data };
}

function Thread({ content }: { content: Content }) {
  const runtime = useExternalStoreRuntime<ThreadMessageLike>({
    messages: [{ role: "assistant", content }],
    isRunning: false,
    convertMessage: (message) => message,
    onNew: async () => undefined,
  });
  return (
    <AssistantRuntimeProvider runtime={runtime}>
      <ChatHelpersProvider value={chatHelpersFor([])}>
        <ThreadPrimitive.Messages components={{ AssistantMessage, UserMessage }} />
      </ChatHelpersProvider>
    </AssistantRuntimeProvider>
  );
}

describe("GenePreview", () => {
  it("draws the first ten genes under the reply, each with its product and organism", () => {
    render(<Thread content={[preview({ url: URL, genes: genes(10) }), REPLY]} />);

    const shown = screen.getByTestId("gene-preview");
    const rows = within(shown).getAllByRole("listitem");
    expect(rows).toHaveLength(10);
    expect(rows[0]).toHaveTextContent(
      "PF3D7_0000000erythrocyte membrane protein 1Plasmodium falciparum 3D7",
    );
    const text = screen.getByText("I kept the secreted proteins.");
    expect(text.compareDocumentPosition(shown)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  });

  it("links to the full table on the site", () => {
    render(<Thread content={[REPLY, preview({ url: URL, genes: genes(2) })]} />);

    const link = screen.getByRole("link", { name: "Open the full table" });
    expect(link).toHaveAttribute("href", URL);
    expect(link).toHaveAttribute("target", "_blank");
  });

  it("shows the latest preview of the turn", () => {
    render(
      <Thread
        content={[
          REPLY,
          preview({ url: URL, genes: genes(3) }),
          preview({ url: URL, genes: genes(1) }),
        ]}
      />,
    );

    expect(
      within(screen.getByTestId("gene-preview")).getAllByRole("listitem"),
    ).toHaveLength(1);
  });

  it("draws nothing for a result with no genes", () => {
    render(<Thread content={[REPLY, preview({ url: URL, genes: [] })]} />);

    expect(screen.queryAllByTestId("gene-preview")).toEqual([]);
  });

  it("names why the site did not return the first genes, and lists none", () => {
    render(
      <Thread
        content={[
          REPLY,
          preview({ url: URL, notRead: { reason: "HTTP 503: Service Unavailable" } }),
        ]}
      />,
    );

    const shown = screen.getByTestId("gene-preview");
    expect(within(shown).queryAllByRole("listitem")).toEqual([]);
    expect(shown).toHaveTextContent(
      "The site did not return the first genes: HTTP 503: Service Unavailable",
    );
  });

  it("draws nothing under a reply with no preview", () => {
    render(<Thread content={[REPLY]} />);

    expect(screen.queryAllByTestId("gene-preview")).toEqual([]);
  });
});
