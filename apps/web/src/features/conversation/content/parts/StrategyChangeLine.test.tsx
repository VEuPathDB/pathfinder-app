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
import type { StrategyChange } from "@strategist/shared";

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

const URL = "https://qa.plasmodb.org/plasmo.qa/app/workspace/strategies/42/9001";
const FOLD = "Gametocyte fold change";

const STARTED: StrategyChange = {
  revisionId: 1,
  rootStepId: "sp",
  steps: [
    {
      id: "sp",
      displayName: "Signal peptide",
      searchName: "GenesWithSignalPeptide",
      kind: "search",
      estimatedSize: 479,
      mark: "added",
    },
  ],
  rows: [
    { kind: "added", step: "Signal peptide", verb: "Added", text: "Signal peptide" },
  ],
  headline: [{ kind: "added", verb: "Started with", rest: "Signal peptide" }],
  stepCount: 1,
  countAfter: 479,
};

const JOINED_STEPS = (mark: "added" | "changed", count: number) => [
  {
    id: "sp",
    displayName: "Signal peptide",
    searchName: "GenesWithSignalPeptide",
    kind: "search",
    estimatedSize: 479,
    mark: "kept" as const,
  },
  {
    id: "fold",
    displayName: FOLD,
    searchName: "GenesByFold",
    kind: "search",
    estimatedSize: count,
    mark,
  },
  {
    id: "join",
    displayName: "Intersect",
    searchName: "boolean_question",
    kind: "combine",
    operator: "INTERSECT" as const,
    primaryInputStepId: "sp",
    secondaryInputStepId: "fold",
    estimatedSize: 61,
    mark: mark === "added" ? ("added" as const) : ("kept" as const),
  },
];

const ADDED: StrategyChange = {
  revisionId: 2,
  rootStepId: "join",
  steps: JOINED_STEPS("added", 1206),
  rows: [
    { kind: "added", step: FOLD, verb: "Added", text: `${FOLD} (Fold change >= 4)` },
  ],
  headline: [{ kind: "added", verb: "Added", rest: FOLD }],
  stepCount: 2,
  countBefore: 479,
  countAfter: 61,
};

const CHANGED: StrategyChange = {
  revisionId: 3,
  rootStepId: "join",
  steps: JOINED_STEPS("changed", 412),
  rows: [
    {
      kind: "changed",
      step: FOLD,
      verb: "Changed",
      text: `${FOLD}: Fold change >= 4 -> 8`,
      settings: [{ name: "Fold change >=", before: "4", after: "8" }],
    },
    {
      kind: "removed",
      step: "Transmembrane domains",
      verb: "Removed",
      text: "Transmembrane domains",
    },
  ],
  headline: [
    { kind: "changed", verb: "Changed", rest: "1 step" },
    { kind: "removed", verb: "removed", rest: "1" },
  ],
  stepCount: 2,
  countBefore: 61,
  countAfter: 23,
};

function reply(text: string) {
  return { type: "text" as const, text };
}

function changed(data: StrategyChange) {
  return { type: "data-strategy-change" as const, data };
}

const FILE = "/strategist/api/v1/exports/conversations/conv-1/result?format=csv";

const PREVIEW = {
  type: "data-result-line" as const,
  data: { size: "23 genes", siteName: "PlasmoDB", downloadUrl: FILE, url: URL },
};

function Thread({ turns, readOnly = false }: { turns: Content[]; readOnly?: boolean }) {
  const runtime = useExternalStoreRuntime<ThreadMessageLike>({
    messages: turns.map((content) => ({ role: "assistant", content })),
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

const THREE_TURNS: Content[] = [
  [reply("You have 479 genes."), changed(STARTED), PREVIEW],
  [reply("Down to 61 genes."), changed(ADDED), PREVIEW],
  [reply("At 8x, 23 genes remain."), changed(CHANGED), PREVIEW],
];

describe("StrategyChangeLine", () => {
  it("names each change with its verb colored by kind", () => {
    render(<Thread turns={THREE_TURNS} />);

    const lines = screen.getAllByTestId("strategy-change-line");
    expect(lines.map((line) => line.textContent)).toEqual([
      expect.stringContaining("Started with Signal peptide"),
      expect.stringContaining(`Added ${FOLD}`),
      expect.stringContaining("Changed 1 step, removed 1"),
    ]);
    const verbs = lines.flatMap((line) =>
      [...line.querySelectorAll("[data-kind]")].map((v) => v.getAttribute("data-kind")),
    );
    expect(verbs).toEqual(["added", "added", "changed", "removed"]);
  });

  it("shows the step count and the count before and after", () => {
    render(<Thread turns={THREE_TURNS} />);

    const lines = screen.getAllByTestId("strategy-change-line");
    expect(lines[0]).toHaveTextContent("1 step · 479");
    expect(lines[1]).toHaveTextContent("2 steps · 479 -> 61");
  });

  it("marks only the latest line as now", () => {
    render(<Thread turns={THREE_TURNS} />);

    const lines = screen.getAllByTestId("strategy-change-line");
    expect(lines.map((line) => within(line).queryAllByText("now").length)).toEqual([
      0, 0, 1,
    ]);
  });

  it("offers the file and the site on the latest line only, and draws no result line", () => {
    render(<Thread turns={THREE_TURNS} />);

    const lines = screen.getAllByTestId("strategy-change-line");
    expect(
      lines.map((line) =>
        within(line)
          .queryAllByRole("link")
          .map((link) => [link.textContent, link.getAttribute("href")]),
      ),
    ).toEqual([
      [],
      [],
      [
        ["Download CSV", FILE],
        ["Open on PlasmoDB", URL],
      ],
    ]);
    expect(screen.getAllByRole("link")).toHaveLength(2);
    expect(screen.queryAllByTestId("result-line")).toEqual([]);
  });

  it("offers no file on a shared thread", () => {
    render(<Thread turns={THREE_TURNS} readOnly />);

    expect(screen.queryAllByRole("link", { name: "Download CSV" })).toEqual([]);
    expect(screen.getAllByRole("link", { name: "Open on PlasmoDB" })).toHaveLength(1);
  });

  it("opens to the changelog and the marked shape, with no way back", () => {
    render(<Thread turns={THREE_TURNS} />);

    const toggles = screen.getAllByRole("button", { name: /Changed 1 step/ });
    fireEvent.click(toggles[0] as HTMLElement);

    const opened = screen.getByTestId("strategy-change-opened");
    const rows = within(opened).getAllByTestId("strategy-change-row");
    expect(rows.map((row) => row.textContent)).toEqual([
      `~Changed ${FOLD}: Fold change >= 4 -> 8`,
      "-Removed Transmembrane domains",
    ]);
    expect(
      within(opened).getByTestId("compact-step-row-fold").parentElement,
    ).toHaveAttribute("data-mark", "changed");
    expect(
      within(opened).getByTestId("compact-step-row-sp").parentElement,
    ).toHaveAttribute("data-mark", "kept");
    expect(screen.queryAllByText(/Go back/)).toEqual([]);
  });

  it("shows no line under a turn that changed nothing, and keeps its result line", () => {
    render(<Thread turns={[[reply("Nothing to change."), PREVIEW]]} />);

    expect(screen.queryAllByTestId("strategy-change-line")).toEqual([]);
    expect(screen.getAllByTestId("result-line")).toHaveLength(1);
    expect(screen.queryAllByTestId("superseded-badge")).toEqual([]);
  });
});
