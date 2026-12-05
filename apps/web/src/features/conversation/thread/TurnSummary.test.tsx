/**
 * @vitest-environment jsdom
 */
import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import {
  AssistantRuntimeProvider,
  ThreadPrimitive,
  useExternalStoreRuntime,
} from "@assistant-ui/react";
import type { ThreadMessageLike } from "@assistant-ui/react";

import { ChatHelpersProvider } from "../runtime/chatHelpersContext";
import { chatHelpersFor } from "../content/parts/threadFixture";
import { AssistantMessage, UserMessage } from "../content/MessageRenderer";

vi.mock("sonner", () => ({
  toast: { error: vi.fn(), success: vi.fn(), message: vi.fn() },
  Toaster: () => null,
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  usePathname: () => "/conversation/conv-1",
}));

type Content = Exclude<ThreadMessageLike["content"], string>;

const FACTS = {
  type: "data-facts" as const,
  data: {
    recordNoun: "gene",
    steps: [],
    rootCount: 288,
    caveats: [
      {
        kind: "unrevisable_subset",
        step: "SignalP",
        sentence: "SignalP cannot be revised on the site",
      },
      {
        kind: "zero_combine",
        operator: "INTERSECT",
        inside: "SignalP",
        insideCount: 288,
        outside: "Exported",
        outsideCount: 0,
        allAmong: false,
        sentence: "Exported returned no genes",
      },
    ],
  },
};
const MEMORY = {
  type: "data-memory-retrieved" as const,
  data: {
    memories: [
      {
        key: "k1",
        kind: "preference",
        name: "default organism",
        summary: "",
        createdAt: "2026-09-13T12:00:00Z",
      },
    ],
  },
};
const SOURCES = {
  type: "data-research.sources" as const,
  data: {
    query: "signal peptide malaria",
    sources: [{ id: "s1", url: "https://example.org/a", title: "A paper" }],
  },
};
const REPLY = { type: "text" as const, text: "The strategy is built." };

function link(title: string) {
  return {
    type: "data-strategy-link" as const,
    data: { strategyId: title, url: `https://qa.plasmodb.org/${title}`, title },
  };
}

function Thread({ content }: { content: Content }) {
  const runtime = useExternalStoreRuntime<ThreadMessageLike>({
    messages: [{ role: "assistant", content }],
    convertMessage: (message) => message,
    onNew: async () => undefined,
  });
  const chat = chatHelpersFor([]);
  return (
    <AssistantRuntimeProvider runtime={runtime}>
      <ChatHelpersProvider value={chat}>
        <ThreadPrimitive.Messages components={{ AssistantMessage, UserMessage }} />
      </ChatHelpersProvider>
    </AssistantRuntimeProvider>
  );
}

function headings(): string[] {
  return within(screen.getByTestId("turn-summary"))
    .getAllByRole("heading", { level: 3 })
    .map((heading) => heading.textContent);
}

describe("TurnSummary", () => {
  it("draws nothing for a reply that carries no summary part", () => {
    render(<Thread content={[REPLY]} />);

    expect(screen.queryAllByTestId("turn-summary")).toHaveLength(0);
  });

  it("draws the turn's records below the reply", () => {
    render(<Thread content={[SOURCES, FACTS, REPLY]} />);

    const summary = screen.getByTestId("turn-summary");
    const reply = screen.getByText("The strategy is built.");
    expect(reply.compareDocumentPosition(summary)).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING,
    );
    expect(within(summary).getByTestId("data-facts")).toBeInTheDocument();
    expect(within(summary).getByText("A paper")).toBeInTheDocument();
  });

  it("starts open and closes from its toggle", () => {
    render(<Thread content={[FACTS, REPLY]} />);

    const toggle = screen.getByTestId("turn-summary-toggle");
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "false");
  });

  it("names the result and the caveats on its toggle", () => {
    render(<Thread content={[FACTS, SOURCES, REPLY]} />);

    expect(screen.getByTestId("turn-summary-label")).toHaveTextContent(
      "Summary · 2 sections · 288 genes · 2 caveats",
    );
  });

  it("names the last result when the message holds several", () => {
    const later = {
      type: "data-facts" as const,
      data: { recordNoun: "gene", steps: [], rootCount: 2 },
    };
    render(<Thread content={[FACTS, REPLY, later]} />);

    expect(screen.getByTestId("turn-summary-label")).toHaveTextContent(
      "Summary · 2 sections · 2 genes",
    );
  });

  it("letters its sections in one fixed order, whatever order they arrived in", () => {
    render(<Thread content={[SOURCES, FACTS, REPLY]} />);

    expect(headings()).toEqual(["A. Strategy", "B. Sources"]);
  });

  it("draws no section for the strategy's graph snapshot", () => {
    const snapshot = {
      type: "data-graph-snapshot" as const,
      data: {
        strategyId: "s1",
        geneCount: 797,
        detachedStepCount: 0,
        nodes: [{ id: "1", searchName: "GroupsByPhyleticPattern", estimatedSize: 797 }],
        edges: [],
      },
    };
    render(<Thread content={[snapshot, FACTS, REPLY]} />);

    expect(headings()).toEqual(["A. Strategy"]);
    expect(screen.queryAllByTestId("data-graph-snapshot")).toHaveLength(0);
  });

  it("keeps only the last of a part that restates the strategy's state", () => {
    render(<Thread content={[link("first"), link("second"), REPLY]} />);

    const summary = screen.getByTestId("turn-summary");
    expect(within(summary).getAllByTestId("data-strategy-link")).toHaveLength(1);
    expect(summary).toHaveTextContent("second");
  });

  it("reads as one column with fewer than three sections and two from three", () => {
    const { unmount } = render(<Thread content={[FACTS, SOURCES, REPLY]} />);
    expect(screen.getByTestId("turn-summary-body")).toHaveAttribute(
      "data-columns",
      "1",
    );
    unmount();

    render(<Thread content={[FACTS, SOURCES, link("first"), REPLY]} />);
    expect(screen.getByTestId("turn-summary-body")).toHaveAttribute(
      "data-columns",
      "2",
    );
  });

  it("gives every section the same heading and body", () => {
    render(<Thread content={[FACTS, SOURCES, link("first"), REPLY]} />);

    const sections = within(screen.getByTestId("turn-summary-body")).getAllByTestId(
      "summary-section",
    );
    expect(sections).toHaveLength(3);
    for (const section of sections) {
      expect(section.querySelector("h3")?.className).toBe(
        sections[0]?.querySelector("h3")?.className,
      );
    }
  });

  it("keeps a refusal in the reply, where it cannot be folded away", () => {
    const refused = {
      type: "data-facts" as const,
      data: { ...FACTS.data, refusal: "The site refused the edit." },
    };
    render(<Thread content={[refused, REPLY]} />);

    const notice = screen.getByTestId("facts-notice");
    expect(notice).toHaveTextContent("The site refused the edit.");
    expect(screen.getByTestId("turn-summary").contains(notice)).toBe(false);
  });

  it("leaves a recalled memory where its tool ran, outside the summary", () => {
    render(<Thread content={[MEMORY, FACTS, REPLY]} />);

    const memory = screen.getByTestId("data-memory-retrieved");
    const reply = screen.getByText("The strategy is built.");
    expect([
      screen.getByTestId("turn-summary").contains(memory),
      memory.compareDocumentPosition(reply),
    ]).toEqual([false, Node.DOCUMENT_POSITION_FOLLOWING]);
  });
});
