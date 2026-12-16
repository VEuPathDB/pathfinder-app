/**
 * @vitest-environment jsdom
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import type { UIMessage } from "ai";

vi.mock("@/lib/components/charts/echartsRegistry", () => ({
  initChart: () => ({
    setOption: vi.fn(),
    resize: vi.fn(),
    dispose: vi.fn(),
    isDisposed: () => false,
  }),
}));

import { useEdaStore } from "@/state/eda";
import { ChatHelpersProvider } from "../../runtime/chatHelpersContext";
import { DataEdaSubsetPreview } from "./DataEdaSubsetPreview";
import { DataEdaViz } from "./DataEdaViz";
import { figureNumberFor } from "./figureNumbers";
import { chatHelpersFor, threadOf, threadPart } from "./threadFixture";
import {
  EDA_ANALYSIS_STATE_FIXTURE,
  EDA_BOXPLOT_FIXTURE,
  EDA_CONTINGENCY_FIXTURE,
  EDA_PCA_FIXTURE,
  EDA_SUBSET_PREVIEW_FIXTURE,
  EDA_TREND_FIXTURE,
  EDA_VOLCANO_VIZ_FIXTURE,
} from "./edaPartFixtures";

const STUDY = "Heat shock response in sensitive mutants (LRR5, DHC)";
const PREVIEW = EDA_SUBSET_PREVIEW_FIXTURE;
const VOLCANO = { ...EDA_VOLCANO_VIZ_FIXTURE, totalPoints: 5511 };
const RETAINED = "1 of 5,511 genes retained: 1 higher in group B; 0 higher in group A";
const FLAT_PREVIEW = { ...PREVIEW, distribution: null };

type Part = UIMessage["parts"][number];

function statePart(): Part {
  return threadPart("data-eda.analysis-state", EDA_ANALYSIS_STATE_FIXTURE);
}

function previewPart(data: object): Part {
  return threadPart("data-eda.subset-preview", data);
}

function vizPart(data: object): Part {
  return threadPart("data-eda.viz", data);
}

function messagesOf(parts: Part[]): UIMessage[] {
  return threadOf(parts);
}

function inThread(parts: Part[], children: ReactNode) {
  return render(
    <ChatHelpersProvider value={chatHelpersFor(messagesOf(parts))}>
      {children}
    </ChatHelpersProvider>,
  );
}

function classesOf(node: HTMLElement): string[] {
  return node.className.split(/\s+/).filter((token) => token !== "");
}

beforeEach(() => {
  useEdaStore.getState().reset();
  useEdaStore.getState().applyAnalysisState(EDA_ANALYSIS_STATE_FIXTURE);
});

describe("figureNumberFor", () => {
  it("numbers the thread's plots in emission order across both kinds", () => {
    const messages = messagesOf([statePart(), previewPart(PREVIEW), vizPart(VOLCANO)]);
    expect(figureNumberFor(messages, PREVIEW)).toBe(1);
    expect(figureNumberFor(messages, VOLCANO)).toBe(2);
  });

  it("numbers a plot that follows a second plot of the same kind", () => {
    const second = { ...VOLCANO, effectSizeLabel: "log2(Fold Change), day 3" };
    const messages = messagesOf([
      previewPart(PREVIEW),
      vizPart(VOLCANO),
      vizPart(second),
    ]);
    expect(figureNumberFor(messages, second)).toBe(3);
  });

  it("gives no number to a subset preview that carries no distribution", () => {
    const messages = messagesOf([previewPart(FLAT_PREVIEW), vizPart(VOLCANO)]);
    expect(figureNumberFor(messages, FLAT_PREVIEW)).toBe(null);
    expect(figureNumberFor(messages, VOLCANO)).toBe(1);
  });

  it("gives no number to a plot an earlier version wrote", () => {
    const { retainedUpIds, ...stale } = VOLCANO;
    const messages = messagesOf([vizPart(stale), vizPart(VOLCANO)]);
    expect(retainedUpIds).toEqual(["PF3D7_0100200"]);
    expect(figureNumberFor(messages, VOLCANO)).toBe(1);
  });

  it("numbers a reduction and a charted statistic among the plots", () => {
    const messages = messagesOf([
      vizPart(VOLCANO),
      threadPart("data-eda.pca", EDA_PCA_FIXTURE),
      threadPart("data-eda.statistics", EDA_CONTINGENCY_FIXTURE),
      threadPart("data-eda.statistics", EDA_BOXPLOT_FIXTURE),
      threadPart("data-eda.statistics", EDA_TREND_FIXTURE),
    ]);
    expect(figureNumberFor(messages, EDA_PCA_FIXTURE)).toBe(2);
    expect(figureNumberFor(messages, EDA_CONTINGENCY_FIXTURE)).toBe(null);
    expect(figureNumberFor(messages, EDA_BOXPLOT_FIXTURE)).toBe(3);
    expect(figureNumberFor(messages, EDA_TREND_FIXTURE)).toBe(4);
  });

  it("gives no number to a reduction an earlier version wrote", () => {
    const { groupCount, ...stale } = EDA_PCA_FIXTURE;
    const messages = messagesOf([threadPart("data-eda.pca", stale), vizPart(VOLCANO)]);
    expect(groupCount).toBe(3);
    expect(figureNumberFor(messages, VOLCANO)).toBe(1);
  });

  it("answers null when the thread does not carry the payload", () => {
    expect(figureNumberFor(messagesOf([previewPart(PREVIEW)]), VOLCANO)).toBe(null);
  });

  it("ties two identical payloads on the first match", () => {
    const messages = messagesOf([vizPart(VOLCANO), vizPart({ ...VOLCANO })]);
    expect(figureNumberFor(messages, VOLCANO)).toBe(1);
    expect(figureNumberFor(messages, { ...VOLCANO })).toBe(1);
  });

  it("numbers durable-task figures in task-row order even if outputs arrive out of order", () => {
    const first = { ...VOLCANO, effectSizeLabel: "Contrast 1", taskId: "task-1" };
    const second = { ...VOLCANO, effectSizeLabel: "Contrast 2", taskId: "task-2" };
    const messages = messagesOf([
      threadPart("data-background-task-started", {
        taskId: "task-1",
        toolName: "run_study_comparison",
        estimatedDurationSeconds: 120,
      }),
      threadPart("data-background-task-started", {
        taskId: "task-2",
        toolName: "run_study_comparison",
        estimatedDurationSeconds: 120,
      }),
      vizPart(second),
      vizPart(first),
    ]);
    expect(figureNumberFor(messages, first)).toBe(1);
    expect(figureNumberFor(messages, second)).toBe(2);
  });
});

describe("the thread's numbered figure captions", () => {
  it("captions the two plots Figure 1 and Figure 2, study first", () => {
    inThread(
      [statePart(), previewPart(PREVIEW), vizPart(VOLCANO)],
      [
        <DataEdaSubsetPreview key="p" data={PREVIEW} />,
        <DataEdaViz key="v" data={VOLCANO} />,
      ],
    );
    expect(
      screen.getAllByTestId("figure-caption").map((node) => node.textContent),
    ).toEqual([
      `Figure 1. ${STUDY} - 6 of 12 Sample, 6 values.`,
      `Figure 2. ${STUDY} - ${RETAINED}.`,
    ]);
  });

  it("centers and italicizes a numbered caption", () => {
    inThread([statePart(), vizPart(VOLCANO)], <DataEdaViz key="v" data={VOLCANO} />);
    expect(classesOf(screen.getByTestId("figure-caption"))).toEqual([
      "mt-2",
      "text-xs",
      "text-muted-foreground",
      "text-center",
      "italic",
    ]);
  });

  it("leaves a plot the thread does not carry unnumbered and left-aligned", () => {
    inThread([statePart()], <DataEdaViz key="v" data={VOLCANO} />);
    const caption = screen.getByTestId("figure-caption");
    expect(caption.textContent).toBe(`${STUDY} - ${RETAINED}.`);
    expect(classesOf(caption)).toEqual(["mt-2", "text-xs", "text-muted-foreground"]);
  });

  it("leaves the caption unnumbered when the thread carries no parts", () => {
    inThread([], <DataEdaViz data={VOLCANO} />);
    const caption = screen.getByTestId("figure-caption");
    expect(caption.textContent).toBe(`${RETAINED}.`);
    expect(classesOf(caption)).toEqual(["mt-2", "text-xs", "text-muted-foreground"]);
  });

  it("leaves a subset preview with no distribution unnumbered", () => {
    inThread(
      [statePart(), previewPart(FLAT_PREVIEW)],
      <DataEdaSubsetPreview key="p" data={FLAT_PREVIEW} />,
    );
    const caption = screen.getByTestId("figure-caption");
    expect(caption.textContent).toBe(`${STUDY} - 6 of 12 Sample.`);
    expect(classesOf(caption)).toEqual(["mt-2", "text-xs", "text-muted-foreground"]);
  });
});
