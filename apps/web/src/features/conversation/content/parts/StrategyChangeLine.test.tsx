/**
 * @vitest-environment jsdom
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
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
  stepsText: "1 step",
  countText: "479",
  addedText: null,
  droppedText: null,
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
  stepsText: "2 steps",
  countText: "479 -> 61",
  addedText: null,
  droppedText: null,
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
  stepsText: "2 steps",
  countText: "61 -> 23",
  addedText: null,
  droppedText: null,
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

  it("carries the count after the change for a reader of the page", () => {
    render(<Thread turns={THREE_TURNS} />);

    expect(
      screen
        .getAllByTestId("strategy-change-line")
        .slice(0, 2)
        .map((line) => line.getAttribute("data-count")),
    ).toEqual(["479", "61"]);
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

  it("lays out every changelog row alike, a fitting row and a wrapping one", () => {
    const TWO_ADDED: StrategyChange = {
      ...ADDED,
      rows: [
        {
          kind: "added",
          step: "Predicted Signal Peptide",
          verb: "Added",
          text: "Predicted Signal Peptide (Organism Plasmodium falciparum 3D7, Version SignalP-6.0)",
        },
        {
          kind: "added",
          step: "Orthology Phylogenetic Profile: Plasmodium falciparum 3D7, Fungi",
          verb: "Added",
          text: "Orthology Phylogenetic Profile: Plasmodium falciparum 3D7, Fungi (Included Species n/a, Excluded Species Fungi, Organism Plasmodium falciparum 3D7)",
        },
      ],
    };
    render(<Thread turns={[[reply("Two steps."), changed(TWO_ADDED)]]} />);
    fireEvent.click(screen.getByRole("button", { name: /Added/ }));

    const rows = within(screen.getByTestId("strategy-change-opened")).getAllByTestId(
      "strategy-change-row",
    );
    const shapes = rows.map((row) => {
      const [marker, words] = Array.from(row.children);
      return {
        nodes: Array.from(row.childNodes).map((node) => node.nodeName),
        row: row.className,
        marker: marker?.className,
        words: words?.className,
        lead: words?.textContent.match(/^\s*/)?.[0],
      };
    });
    expect(shapes[0]).toEqual(shapes[1]);
    expect(shapes[0]).toEqual({
      nodes: ["SPAN", "SPAN"],
      row: "flex gap-1 text-xs",
      marker: "shrink-0 font-mono text-success",
      words: "min-w-0",
      lead: "",
    });
    expect(rows.map((row) => row.textContent.includes("  "))).toEqual([false, false]);
  });

  it("sits on the muted surface inside a border, apart from the reply", () => {
    render(<Thread turns={THREE_TURNS} />);

    const lines = screen.getAllByTestId("strategy-change-line");
    for (const line of lines) {
      expect(line).toHaveClass("rounded-lg", "border", "bg-muted");
      expect(line).not.toHaveClass("bg-card");
    }
    expect(lines.at(-1)).toHaveClass("border-border");
  });

  it("draws the opened tree on the thread's card surface", () => {
    render(<Thread turns={THREE_TURNS} />);
    fireEvent.click(
      screen.getAllByRole("button", { name: /Changed 1 step/ })[0] as HTMLElement,
    );

    const tree = within(screen.getByTestId("strategy-change-opened")).getByTestId(
      "strategy-change-tree",
    );
    expect(tree).toHaveClass("rounded-md", "border", "border-border", "bg-card");
    expect(within(tree).getByTestId("compact-step-row-fold")).toBeInTheDocument();
  });

  it("shows no line under a turn that changed nothing, and keeps its result line", () => {
    render(<Thread turns={[[reply("Nothing to change."), PREVIEW]]} />);

    expect(screen.queryAllByTestId("strategy-change-line")).toEqual([]);
    expect(screen.getAllByTestId("result-line")).toHaveLength(1);
    expect(screen.queryAllByTestId("superseded-badge")).toEqual([]);
  });

  describe("the genes a change moved", () => {
    const RECORD = "https://qa.plasmodb.org/plasmo.qa/app/record/gene/PF3D7_0100300";
    const MOVED: StrategyChange = {
      ...CHANGED,
      added: { count: 1, ids: ["PF3D7_0100300"], tooLarge: false },
      dropped: {
        count: 2,
        ids: ["PF3D7_0100100", "PF3D7_0100200"],
        tooLarge: false,
      },
      addedText: "+1 gene",
      droppedText: "-2 genes",
    };
    const LINKS = { type: "data-reply-links" as const, data: { links: [RECORD] } };

    function openMoved(change: StrategyChange, extra: Content = []) {
      render(<Thread turns={[[reply("Narrowed."), changed(change), ...extra]]} />);
      fireEvent.click(screen.getByRole("button", { name: /Changed 1 step/ }));
      return screen.getByTestId("strategy-change-opened");
    }

    beforeEach(() => {
      Object.defineProperty(navigator, "clipboard", {
        value: { writeText: vi.fn().mockResolvedValue(undefined) },
        configurable: true,
      });
    });

    it("keeps the folded line free of the genes", () => {
      render(<Thread turns={[[reply("Narrowed."), changed(MOVED)]]} />);

      expect(screen.queryAllByTestId("gene-moves")).toEqual([]);
      expect(screen.getByTestId("strategy-change-line")).not.toHaveTextContent(
        "PF3D7_0100100",
      );
    });

    it("counts the genes the change added and dropped once opened", () => {
      const opened = openMoved(MOVED);

      expect(
        within(opened)
          .getAllByTestId("gene-moves")
          .map((each) => each.querySelector("button")?.textContent),
      ).toEqual(["+1 gene", "-2 genes"]);
    });

    it("copies the dropped ids one per line", async () => {
      const opened = openMoved(MOVED);
      const [, dropped] = within(opened).getAllByTestId("gene-moves");

      await userEvent.click(
        within(dropped as HTMLElement).getByRole("button", { name: /Copy/ }),
      );

      expect(navigator.clipboard.writeText).toHaveBeenCalledWith(
        "PF3D7_0100100\nPF3D7_0100200",
      );
    });

    it("downloads the added ids as a text file in the browser", async () => {
      const made: Blob[] = [];
      const createObjectURL = vi.fn((blob: Blob) => {
        made.push(blob);
        return "blob:genes";
      });
      Object.assign(globalThis.URL, { createObjectURL, revokeObjectURL: vi.fn() });
      const opened = openMoved(MOVED);
      const [added] = within(opened).getAllByTestId("gene-moves");

      await userEvent.click(
        within(added as HTMLElement).getByRole("button", { name: /Download/ }),
      );

      expect(made).toHaveLength(1);
      expect(await made[0]?.text()).toBe("PF3D7_0100300");
      expect(made[0]?.type).toBe("text/plain");
    });

    it("lists and copies the ids by keyboard alone", async () => {
      const user = userEvent.setup();
      const writeText = vi.spyOn(navigator.clipboard, "writeText");
      const opened = openMoved(MOVED);
      const [, dropped] = within(opened).getAllByTestId("gene-moves");
      const toggle = within(dropped as HTMLElement).getByRole("button", {
        name: "-2 genes",
      });

      toggle.focus();
      await user.keyboard("{Enter}");
      await user.tab();
      await user.keyboard("{Enter}");

      expect(toggle).toHaveAttribute("aria-expanded", "true");
      expect(
        within(dropped as HTMLElement).getByTestId("gene-moves-ids"),
      ).toHaveTextContent("PF3D7_0100100PF3D7_0100200");
      expect(writeText).toHaveBeenCalledWith("PF3D7_0100100\nPF3D7_0100200");
    });

    it("links an id only to a record page the reply vouched for", async () => {
      const opened = openMoved(MOVED, [LINKS]);
      const [added, dropped] = within(opened).getAllByTestId("gene-moves");
      await userEvent.click(
        within(added as HTMLElement).getByRole("button", { name: "+1 gene" }),
      );
      await userEvent.click(
        within(dropped as HTMLElement).getByRole("button", { name: "-2 genes" }),
      );

      expect(
        within(added as HTMLElement).getByRole("link", { name: "PF3D7_0100300" }),
      ).toHaveAttribute("href", RECORD);
      expect(within(dropped as HTMLElement).queryAllByRole("link")).toEqual([]);
    });

    it("says a result too large to list moved genes it cannot list", () => {
      const opened = openMoved({
        ...CHANGED,
        added: { tooLarge: true },
        dropped: { tooLarge: true },
      });

      expect(within(opened).getByTestId("gene-moves-too-large")).toHaveTextContent(
        "Too many genes to list",
      );
      expect(
        within(opened).queryAllByRole("button", { name: /Copy|Download/ }),
      ).toEqual([]);
    });

    it("shows only the counts of ids a share withholds", () => {
      const opened = openMoved({
        ...CHANGED,
        added: { count: 1, tooLarge: false },
        dropped: { count: 2, tooLarge: false },
        addedText: "+1 gene",
        droppedText: "-2 genes",
      });

      expect(
        within(opened)
          .getAllByTestId("gene-moves")
          .map((each) => each.textContent),
      ).toEqual(["+1 gene", "-2 genes"]);
      expect(
        within(opened).queryAllByRole("button", { name: /Copy|Download/ }),
      ).toEqual([]);
    });

    it("hides -0 genes on a brand-new build and hides the mini shape once opened", () => {
      const INITIAL: StrategyChange = {
        ...STARTED,
        headline: [{ kind: "added", verb: "Built", rest: "the strategy" }],
        countBefore: null,
        added: { count: 479, ids: ["PF3D7_0100300"], tooLarge: false },
        dropped: { count: 0, ids: [], tooLarge: false },
        addedText: "+479 genes",
        droppedText: "-0 genes",
      };
      render(<Thread turns={[[reply("Built it."), changed(INITIAL)]]} />);

      expect(screen.getByTestId("change-shape")).toBeInTheDocument();
      fireEvent.click(screen.getByRole("button", { name: /Built the strategy/ }));

      expect(screen.queryByTestId("change-shape")).toBeNull();
      const opened = screen.getByTestId("strategy-change-opened");
      expect(
        within(opened)
          .getAllByTestId("gene-moves")
          .map((each) => each.querySelector("button")?.textContent),
      ).toEqual(["+479 genes"]);
    });
  });
});
