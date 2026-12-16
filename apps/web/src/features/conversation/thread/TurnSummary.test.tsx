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
    sizeText: "288 genes",
    resultText: "Result: 288 genes",
    countRows: [],
    caveatsText: "2 caveats",
    showsStrategy: true,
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
const STRATEGY = {
  type: "data-facts" as const,
  data: {
    recordNoun: "gene",
    showsStrategy: true,
    steps: [
      {
        stepId: "sp",
        displayName: "Predicted Signal Peptide",
        count: 479,
        countText: "479 genes",
        removalLines: [],
      },
    ],
    rootCount: 375,
    sizeText: "375 genes",
    resultText: "Result: 375 genes",
    countRows: [],
    caveatsText: null,
    lastChange: { what: "built the strategy", after: 375 },
    strategyLink: {
      siteId: "plasmodb",
      url: "https://qa.plasmodb.org/plasmo.qa/app/workspace/strategies/1/2/summary:_default",
    },
  },
};
const CHANGE = {
  type: "data-strategy-change" as const,
  data: {
    revisionId: 1,
    rootStepId: "sp",
    steps: [
      {
        id: "sp",
        displayName: "Predicted Signal Peptide",
        searchName: "GenesWithSignalPeptide",
        kind: "search",
        estimatedSize: 479,
        mark: "added",
      },
    ],
    rows: [
      {
        kind: "added",
        step: "Predicted Signal Peptide",
        verb: "Added",
        text: "Predicted Signal Peptide",
      },
    ],
    headline: [
      { kind: "added", verb: "Started with", rest: "Predicted Signal Peptide" },
    ],
    stepCount: 1,
    countAfter: 375,
    stepsText: "1 strategy step",
    countText: "375",
    addedText: null,
    droppedText: null,
  },
};

const SAVED = {
  type: "data-facts" as const,
  data: {
    recordNoun: "gene",
    sizeText: null,
    resultText: null,
    countRows: [],
    caveatsText: null,
    saved: [
      {
        kind: "gene_set",
        name: "exported",
        count: 12,
        text: "Saved gene set exported, 12 genes",
      },
    ],
  },
};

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
  fireEvent.click(screen.getByTestId("turn-summary-toggle"));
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

  it("starts folded and opens from its toggle", () => {
    render(<Thread content={[FACTS, REPLY]} />);

    const toggle = screen.getByTestId("turn-summary-toggle");
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.getByTestId("turn-summary-body").parentElement).toHaveStyle({
      visibility: "hidden",
    });
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByTestId("turn-summary-body").parentElement).toHaveStyle({
      visibility: "visible",
    });
  });

  it("names the result, caveats, and source count on the Details toggle", () => {
    render(<Thread content={[FACTS, SOURCES, REPLY]} />);

    expect(screen.getByTestId("turn-summary-label")).toHaveTextContent(
      "Details · 288 genes · 2 caveats · 1 source",
    );
  });

  it("uses Sources (N) as the toggle label when the message only cites sources", () => {
    render(<Thread content={[SOURCES, REPLY]} />);

    expect(screen.getByTestId("turn-summary-label")).toHaveTextContent("Sources (1)");
  });

  it("merges and deduplicates multiple source calls into one Sources table", () => {
    const secondSources = {
      type: "data-research.sources" as const,
      data: {
        query: "",
        sources: [
          { id: "s1b", url: "https://example.org/a", title: "A paper" },
          { id: "s2", url: "https://doi.org/10.1000/xyz", title: "Second paper" },
        ],
      },
    };
    render(<Thread content={[SOURCES, secondSources, REPLY]} />);

    expect(screen.getByTestId("turn-summary-label")).toHaveTextContent("Sources (2)");
    expect(headings()).toEqual(["Sources (2)"]);
    expect(screen.getAllByTestId("data-research-sources")).toHaveLength(1);
    expect(screen.getByText("Second paper")).toBeInTheDocument();
  });

  it("names the last result when the message holds several", () => {
    const later = {
      type: "data-facts" as const,
      data: {
        recordNoun: "gene",
        steps: [],
        rootCount: 2,
        sizeText: "2 genes",
        resultText: "Result: 2 genes",
        countRows: [],
        caveatsText: null,
        showsStrategy: true,
      },
    };
    render(<Thread content={[FACTS, REPLY, later]} />);

    expect(screen.getByTestId("turn-summary-label")).toHaveTextContent(
      "Details · 2 genes",
    );
  });

  it("orders its sections cleanly without A./B. prefixes", () => {
    render(<Thread content={[SOURCES, FACTS, REPLY]} />);

    expect(headings()).toEqual(["Strategy", "Sources (1)"]);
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

    expect(headings()).toEqual(["Strategy"]);
    expect(screen.queryAllByTestId("data-graph-snapshot")).toHaveLength(0);
  });

  it("draws no strategy from facts the server does not show it in", () => {
    const preview = {
      type: "data-facts" as const,
      data: { ...STRATEGY.data, showsStrategy: false },
    };
    render(<Thread content={[preview, REPLY]} />);

    expect(screen.queryAllByTestId("turn-summary")).toHaveLength(0);
  });

  it("draws no section for a comparison its own card already shows", () => {
    const compared = {
      type: "data-facts" as const,
      data: {
        ...STRATEGY.data,
        showsStrategy: false,
        comparisons: [
          {
            variants: [
              { label: "SignalP-5.0", geneCount: 649, differsBy: {} },
              { label: "SignalP-6.0", geneCount: 479, differsBy: {} },
            ],
          },
        ],
      },
    };
    render(<Thread content={[compared, CHANGE, REPLY]} />);

    expect(screen.queryAllByTestId("turn-summary")).toHaveLength(0);
  });

  it("keeps the evidence of facts that do not show the strategy", () => {
    render(
      <Thread
        content={[
          {
            type: "data-facts",
            data: {
              ...STRATEGY.data,
              showsStrategy: false,
              caveats: FACTS.data.caveats,
              caveatsText: FACTS.data.caveatsText,
            },
          },
          CHANGE,
          REPLY,
        ]}
      />,
    );

    const summary = screen.getByTestId("turn-summary");
    expect([
      within(summary).getAllByTestId("facts-caveat").length,
      within(summary).queryAllByTestId("facts-step").length,
      within(summary).queryAllByTestId("facts-root-count").length,
      within(summary).queryAllByTestId("facts-last-change").length,
      within(summary).queryAllByRole("link").length,
    ]).toEqual([2, 0, 0, 0, 0]);
    expect(screen.getByTestId("turn-summary-label")).toHaveTextContent(
      "Details · 2 caveats",
    );
  });

  it("shows the strategy under a reply that changed nothing", () => {
    render(<Thread content={[STRATEGY, REPLY]} />);

    const summary = screen.getByTestId("turn-summary");
    expect(within(summary).getByTestId("facts-root-count")).toHaveAttribute(
      "data-count",
      "375",
    );
  });

  it("stacks all summary sections in a single column so no section splits awkwardly", () => {
    const { unmount } = render(<Thread content={[FACTS, SOURCES, REPLY]} />);
    expect(screen.getByTestId("turn-summary-body")).toHaveAttribute(
      "data-columns",
      "1",
    );
    unmount();

    render(<Thread content={[FACTS, SOURCES, SAVED, REPLY]} />);
    expect(screen.getByTestId("turn-summary-body")).toHaveAttribute(
      "data-columns",
      "1",
    );
  });

  it("gives every section the same heading and body", () => {
    render(<Thread content={[FACTS, SOURCES, SAVED, REPLY]} />);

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
