/**
 * @vitest-environment jsdom
 */
import { describe, it, expect, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import {
  AssistantRuntimeProvider,
  ThreadPrimitive,
  useExternalStoreRuntime,
} from "@assistant-ui/react";
import type { ThreadMessageLike } from "@assistant-ui/react";
import { reduceSnapshot } from "@veupathdb/assistant-client";
import type { DataPart, TextPart } from "@veupathdb/assistant-client";
import type { DataPartKind } from "@strategist/shared";

import { useSettingsStore } from "@/state/useSettingsStore";

import { ChatHelpersProvider, type ChatHelpers } from "../runtime/chatHelpersContext";

import { AssistantMessage, UserMessage } from "./MessageRenderer";
import { coreDataPartComponents } from "./coreDataParts";
import { edaDataPartComponents } from "./edaDataParts";
import { auditDataPartComponents } from "./auditDataParts";
import { strategyDataPartComponents } from "./strategyDataParts";
import { dataPartComponents } from "./contentComponents";
import { DEFAULT_MODEL } from "@/lib/models/__fixtures__/models";

const toastError = vi.hoisted(() => vi.fn());
vi.mock("sonner", () => ({
  toast: { error: toastError, success: vi.fn(), message: vi.fn() },
  Toaster: () => null,
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  usePathname: () => "/conversation/conv-1",
}));

vi.mock("@/lib/components/charts/echartsRegistry", () => ({
  initChart: () => ({
    setOption: vi.fn(),
    resize: vi.fn(),
    dispose: vi.fn(),
    isDisposed: () => false,
  }),
}));

// A kind this app never registers, in the shape a second assistant would use.
const FOREIGN_KIND = "data-other.gene-view";

const STUB_CHAT = { messages: [], status: "ready" } as unknown as ChatHelpers;

function Thread({ content }: { content: ThreadMessageLike["content"] }) {
  const runtime = useExternalStoreRuntime<ThreadMessageLike>({
    messages: [{ role: "assistant", content }],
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

describe("dataPartComponents merge", () => {
  it("contains every core renderer", () => {
    for (const kind of Object.keys(coreDataPartComponents)) {
      expect(Object.hasOwn(dataPartComponents, kind)).toBe(true);
    }
  });

  it("contains every strategy renderer", () => {
    for (const kind of Object.keys(strategyDataPartComponents)) {
      expect(Object.hasOwn(dataPartComponents, kind)).toBe(true);
    }
  });

  it("contains every eda renderer", () => {
    for (const kind of Object.keys(edaDataPartComponents)) {
      expect(Object.hasOwn(dataPartComponents, kind)).toBe(true);
    }
  });

  it("contains every audit renderer", () => {
    for (const kind of Object.keys(auditDataPartComponents)) {
      expect(Object.hasOwn(dataPartComponents, kind)).toBe(true);
    }
  });

  it("keeps the four sources disjoint", () => {
    const kinds = [
      ...Object.keys(coreDataPartComponents),
      ...Object.keys(strategyDataPartComponents),
      ...Object.keys(edaDataPartComponents),
      ...Object.keys(auditDataPartComponents),
    ];
    expect(kinds).toHaveLength(new Set(kinds).size);
  });

  it("adds nothing beyond the four sources", () => {
    const sources = new Set([
      ...Object.keys(coreDataPartComponents),
      ...Object.keys(strategyDataPartComponents),
      ...Object.keys(edaDataPartComponents),
      ...Object.keys(auditDataPartComponents),
    ]);
    expect(new Set(Object.keys(dataPartComponents))).toEqual(sources);
  });

  it("has no renderer for a kind another assistant registers", () => {
    const kind: DataPartKind = FOREIGN_KIND;
    expect(Object.hasOwn(dataPartComponents, kind)).toBe(false);
  });
});

describe("message dispatch", () => {
  it("renders a core part through the merged map", () => {
    render(
      <Thread
        content={[
          {
            type: "data-memory-retrieved",
            data: {
              memories: [
                {
                  key: "k1",
                  kind: "gene_set_note",
                  name: "Kinases",
                  summary: "",
                  createdAt: "2026-09-13T12:00:00Z",
                },
              ],
            },
          },
        ]}
      />,
    );
    expect(screen.getByTestId("data-memory-retrieved")).toBeInTheDocument();
    expect(toastError).not.toHaveBeenCalled();
  });

  it("shows a memory part logged before memories carried a date as stale", () => {
    const view = render(
      <Thread
        content={[
          {
            type: "data-memory-retrieved",
            data: {
              memories: [
                { key: "k1", kind: "case", name: "Kinases", summary: "" },
                { key: "k2", kind: "case", name: "Kinases", summary: "" },
              ],
            },
          },
        ]}
      />,
    );
    expect(screen.getByTestId("stale-part-notice")).toHaveTextContent(
      "Recalled memories from an earlier version of Strategist can't be shown.",
    );
    expect(view.container.textContent).not.toContain("Invalid Date");
    expect(toastError).not.toHaveBeenCalled();
  });

  it("renders no standalone card for the task parts the started card owns", () => {
    render(
      <Thread
        content={[
          {
            type: "data-task-progress",
            data: { taskId: "t1", percent: 0.5, message: "Halfway" },
          },
          {
            type: "data-task-completed",
            data: { taskId: "t1", status: "success" },
          },
        ]}
      />,
    );
    expect(screen.queryByTestId("data-task-progress")).toBeNull();
    expect(screen.queryByTestId("data-task-completed")).toBeNull();
    expect(toastError).not.toHaveBeenCalled();
  });

  it("renders no card for the tool summary the trace reads", () => {
    render(
      <Thread
        content={[
          {
            type: "data-tool-summary",
            data: {
              toolCallId: "call_1",
              action: "Previewed samples",
              result: "6 of 12 Sample",
              status: "ok",
            },
          },
        ]}
      />,
    );
    expect(screen.queryByText("6 of 12 Sample")).toBeNull();
    expect(toastError).not.toHaveBeenCalled();
  });

  it("renders a strategy part through the merged map", () => {
    render(
      <Thread
        content={[
          {
            type: "data-gene-set",
            data: {
              geneSetId: "gs1",
              name: "Test Set",
              geneCount: 42,
              siteId: "plasmodb",
            },
          },
        ]}
      />,
    );
    expect(screen.getByTestId("data-gene-set")).toBeInTheDocument();
    expect(toastError).not.toHaveBeenCalled();
  });

  it("renders the eda analysis-state card through the merged map", () => {
    render(
      <Thread
        content={[
          {
            type: "data-eda.analysis-state",
            data: {
              siteId: "plasmodb",
              datasetId: "DS_53f554ec6a",
              studyId: "STUDY_53f554ec6a",
              analysisId: "t4fszEJ",
              revision: 1,
              studyDisplayName: "Rodent malaria phenotypes",
              displayName: "berghei subset",
              numFilters: 1,
              numComputations: 2,
              filters: [],
              filterSummaries: ["Species is one of P. berghei"],
              entityCounts: [],
              canExportRows: false,
            },
          },
        ]}
      />,
    );
    const card = screen.getByTestId("data-eda-analysis-state");
    expect(within(card).getByTestId("figure-title").closest("h3")?.textContent).toBe(
      "Rodent malaria phenotypes",
    );
    expect(card).toHaveTextContent("berghei subset");
    expect(card).toHaveTextContent("2 computations");
    expect(screen.getByTestId("data-eda-filter-chip-0")).toHaveTextContent(
      "Species is one of P. berghei",
    );
    expect(toastError).not.toHaveBeenCalled();
  });

  it("renders the eda subset preview with each count against its total", () => {
    render(
      <Thread
        content={[
          {
            type: "data-eda.subset-preview",
            data: {
              datasetId: "DS_e973eadd57",
              analysisId: "t4fszEJ",
              entityCounts: [
                {
                  entityId: "GENE_PHENOTYPE_DATA_ENTITY",
                  entityDisplayName: "Gene phenotype",
                  count: 4011,
                  unfilteredCount: 4279,
                },
              ],
              distribution: {
                variableId: "VAR_035294d0",
                variableDisplayName: "Species",
                labels: ["P. berghei", "P. falciparum", "P. yoelii"],
                values: [4011, 4130, 268],
                subsetSize: 4279,
                numVarValues: 8409,
                numMissingCases: 0,
                isMultiValued: true,
              },
              distributionNote: null,
            },
          },
        ]}
      />,
    );
    const card = screen.getByTestId("data-eda-subset-preview");
    expect(card).toHaveTextContent("4,011 of 4,279 Gene phenotype");
    expect(screen.getByTestId("data-eda-subset-bin-1")).toHaveTextContent(
      "P. falciparum 4,130",
    );
    expect(screen.getByTestId("data-eda-subset-coverage")).toHaveTextContent(
      "8409 of 4279 records have a value",
    );
    expect(screen.getByTestId("data-eda-subset-multivalued")).toHaveTextContent(
      "one record can carry several values",
    );
    expect(toastError).not.toHaveBeenCalled();
  });

  it("renders the eda viz card with the compute's retained count", () => {
    render(
      <Thread
        content={[
          {
            type: "data-eda.viz",
            data: {
              datasetId: "DS_e973eadd57",
              analysisId: "t4fszEJ",
              chart: "volcano",
              effectSizeLabel: "log2(Fold Change)",
              effectSizeThreshold: 1,
              significanceThreshold: 0.05,
              effectDirection: "upAndDown",
              totalPoints: 5511,
              retainedPoints: 0,
              retainedUpIds: [],
              retainedDownIds: [],
              points: [
                {
                  pointId: "PF3D7_MIT04200",
                  effectSize: -1.49447459261845,
                  pValue: null,
                  adjustedPValue: null,
                  retained: false,
                },
              ],
            },
          },
        ]}
      />,
    );
    expect(screen.getByTestId("data-eda-viz")).toBeInTheDocument();
    expect(screen.getByText("log2(Fold Change)").tagName).toBe("FIGCAPTION");
    expect(screen.getByTestId("eda-viz-volcano")).toHaveAttribute("role", "img");
    expect(screen.getByTestId("figure-caption")).toHaveTextContent(
      "0 of 5,511 genes retained: 0 higher in group B; 0 higher in group A.",
    );
    expect(screen.getByTestId("eda-viz-volcano-selection")).toHaveTextContent(
      "0 genes selected at these thresholds: 0 higher in group B; 0 higher in group A",
    );
    expect(screen.getByTestId("eda-viz-volcano-dropped")).toHaveTextContent(
      "1 point without a p-value was not plotted",
    );
    expect(toastError).not.toHaveBeenCalled();
  });

  it("shows the failure of a dead turn rebuilt from the log", () => {
    const errorText = "The worker running this turn stopped before it finished.";
    const messages = reduceSnapshot([
      { type: "user-message", message: { id: "u1", role: "user", parts: [] } },
      { type: "start", messageId: "a1" },
      { type: "text-start", id: "t" },
      { type: "text-delta", id: "t", delta: "Looking at PlasmoDB kinases" },
      { type: "text-end", id: "t" },
      { type: "error", errorText },
      { type: "data-turn-failed", data: { errorText } },
      { type: "finish", finishReason: "error" },
      { type: "done" },
    ]);

    const rebuilt = (messages[1]?.parts ?? [])
      .filter(
        (part): part is TextPart | DataPart =>
          part.type === "text" || part.type.startsWith("data-"),
      )
      .map((part) =>
        part.type === "text" ? { type: "text" as const, text: part.text } : part,
      );

    render(<Thread content={rebuilt} />);

    expect(screen.getByTestId("failure-notice")).toBeInTheDocument();
    expect(screen.getByText(errorText)).toBeInTheDocument();
    expect(toastError).not.toHaveBeenCalled();
  });

  it("replays a stored turn that holds a retired strategy part without a notice", () => {
    const messages = reduceSnapshot([
      { type: "user-message", message: { id: "u1", role: "user", parts: [] } },
      { type: "start", messageId: "a1" },
      {
        type: "data-strategy-meta",
        data: {
          strategyId: "s1",
          name: "Kinases",
          isSaved: false,
          estimatedSize: 87,
          recordClassName: "TranscriptRecordClasses.TranscriptRecordClass",
        },
      },
      {
        type: "data-strategy-link",
        data: { strategyId: "s1", url: "https://qa.plasmodb.org/plasmo.qa/app" },
      },
      { type: "text-start", id: "t" },
      { type: "text-delta", id: "t", delta: "The strategy returns 87 genes." },
      { type: "text-end", id: "t" },
      { type: "finish", finishReason: "stop" },
      { type: "done" },
    ]);

    const rebuilt = (messages[1]?.parts ?? [])
      .filter(
        (part): part is TextPart | DataPart =>
          part.type === "text" || part.type.startsWith("data-"),
      )
      .map((part) =>
        part.type === "text" ? { type: "text" as const, text: part.text } : part,
      );

    const view = render(<Thread content={rebuilt} />);

    expect(rebuilt.map((part) => part.type)).toEqual([
      "data-strategy-meta",
      "data-strategy-link",
      "text",
    ]);
    expect(screen.getByText("The strategy returns 87 genes.")).toBeInTheDocument();
    expect(view.container.textContent).not.toContain("qa.plasmodb.org");
    expect(toastError).not.toHaveBeenCalled();
  });

  it("puts no model, token or cost pill above the message", () => {
    const usage = [
      {
        type: "data-lead-usage" as const,
        data: { modelId: DEFAULT_MODEL.id, tokens: 41800, costUsd: "0.0131" },
      },
    ];
    useSettingsStore.setState({ showTokenUsage: true });
    const view = render(<Thread content={usage} />);
    expect(view.queryAllByTestId("model-badge")).toHaveLength(0);
    expect(view.container.textContent).not.toContain(DEFAULT_MODEL.modelName);
    expect(view.container.textContent).not.toContain("41.8K");
  });

  it("renders no standalone card for draft snapshots handled by the rail", () => {
    const view = render(
      <Thread
        content={[
          {
            type: "data-draft-snapshot",
            data: {
              committed: false,
              activeHandle: "s1",
              steps: [{ handle: "s1", kind: "leaf", label: "Kinases", totalCount: 12 }],
            },
          },
        ]}
      />,
    );
    expect(view.container.textContent).toBe("");
    expect(toastError).not.toHaveBeenCalled();
  });

  it("falls back and reports when the kind has no renderer", () => {
    render(<Thread content={[{ type: FOREIGN_KIND, data: { count: 1 } }]} />);
    expect(toastError).toHaveBeenCalledWith(
      `Unknown data part: ${FOREIGN_KIND}`,
      expect.anything(),
    );
  });

  it("renders data-code-execution and data-execution-plan parts without unknown-part errors", () => {
    render(
      <Thread
        content={[
          {
            type: "data-execution-plan",
            data: {
              id: "plan-dispatch",
              goal: "Check secreted genes",
              steps: [{ id: "s1", title: "Search signals", status: "done" }],
            },
          },
          {
            type: "data-code-execution",
            data: {
              id: "code-dispatch",
              status: "completed",
              title: "Rank overlap",
              stdout: "top=PF3D7_0100100",
            },
          },
        ]}
      />,
    );
    expect(screen.getByTestId("data-execution-plan")).toHaveTextContent(
      "Check secreted genes",
    );
    expect(screen.getByTestId("data-code-execution")).toHaveTextContent(
      "top=PF3D7_0100100",
    );
    expect(toastError).not.toHaveBeenCalled();
  });
});
