/**
 * @vitest-environment jsdom
 */
import {
  afterAll,
  afterEach,
  beforeAll,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { setupServer } from "msw/node";

const routerPush = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: routerPush }) }));

import { chatUrl } from "@/lib/routes";
import { useEdaStore } from "@/state/eda";
import { useSessionStore } from "@/state/useSessionStore";
import { ExportStepButton } from "./ExportStepButton";

const server = setupServer();
const requested: string[] = [];

function analysis(overrides: Record<string, unknown> = {}) {
  return {
    siteId: "plasmodb",
    datasetId: "DS_e973eadd57",
    studyId: "STUDY_e973eadd57",
    analysisId: "a-1",
    revision: 0,
    studyDisplayName: "Heat shock response",
    displayName: "Unsaved analysis",
    numFilters: 0,
    numComputations: 1,
    filters: [],
    filterSummaries: [],
    entityCounts: [],
    canExportRows: true,
    ...overrides,
  };
}

function figure(overrides: Record<string, unknown> = {}) {
  return {
    datasetId: "DS_e973eadd57",
    analysisId: "a-1",
    chart: "volcano" as const,
    effectSizeLabel: "log2(Fold Change)",
    effectSizeThreshold: 1,
    significanceThreshold: 0.05,
    effectDirection: "upAndDown" as const,
    totalPoints: 1,
    retainedPoints: 1,
    retainedUpIds: ["PF3D7_0100200"],
    retainedDownIds: [],
    points: [
      {
        pointId: "PF3D7_0100200",
        effectSize: 3.94,
        pValue: 0.00002,
        adjustedPValue: 0.00014,
        retained: true,
      },
    ],
    comparison: { groupA: ["normal"], groupB: ["febrile"] },
    ...overrides,
  };
}

beforeAll(() => {
  server.listen({ onUnhandledRequest: "error" });
  server.events.on("request:start", ({ request }) => {
    requested.push(request.url);
  });
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());
beforeEach(() => {
  requested.length = 0;
  routerPush.mockClear();
  useEdaStore.getState().reset();
  useSessionStore.getState().setPendingUserSubmission(null);
});

describe("ExportStepButton", () => {
  it("is disabled while the analysis holds no filter and no figure", () => {
    useEdaStore.getState().applyAnalysisState(analysis());
    render(<ExportStepButton conversationId="conv-1" />);
    expect(screen.getByRole("button", { name: "Export as step" })).toBeDisabled();
    expect(screen.getByTestId("eda-export-blocked")).toHaveTextContent(
      "Add a filter or run a comparison to export a step.",
    );
  });

  it("can hide the inline blocked note while keeping the disabled tooltip", () => {
    useEdaStore.getState().applyAnalysisState(analysis());
    render(<ExportStepButton conversationId="conv-1" showBlockedNote={false} />);
    const button = screen.getByRole("button", { name: "Export as step" });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute(
      "title",
      "Add a filter or run a comparison to export a step.",
    );
    expect(screen.queryByTestId("eda-export-blocked")).toBeNull();
  });

  it("is disabled and says why when the analysis cannot export rows", () => {
    useEdaStore.getState().applyAnalysisState(analysis({ canExportRows: false }));
    useEdaStore.getState().applyViz(figure());
    render(<ExportStepButton conversationId="conv-1" />);
    expect(screen.getByRole("button", { name: "Export as step" })).toBeDisabled();
    expect(screen.getByTestId("eda-export-blocked")).toHaveTextContent(
      "This study cannot export genes as a step.",
    );
  });

  it("is disabled while a comparison is recorded but its figure is not read", () => {
    useEdaStore.getState().applyAnalysisState(
      analysis({
        compute: {
          method: "DESeq",
          identifierVariable: "Gene",
          valueVariable: "Antisense Count",
          comparatorVariable: "temperature_condition",
          groupA: ["normal"],
          groupB: ["febrile"],
        },
      }),
    );
    render(<ExportStepButton conversationId="conv-1" />);
    expect(screen.getByRole("button", { name: "Export as step" })).toBeDisabled();
  });

  it("asks the chat to add the subset's genes and writes nothing itself", async () => {
    useEdaStore.getState().applyAnalysisState(
      analysis({
        numFilters: 2,
        numComputations: 0,
        filterSummaries: ["temperature_condition is febrile", "strain is 3D7"],
      }),
    );
    render(<ExportStepButton conversationId="conv-1" />);
    await userEvent.click(screen.getByRole("button", { name: "Export as step" }));
    expect(useSessionStore.getState().pendingUserSubmission).toEqual({
      conversationId: "conv-1",
      content:
        "Add the genes of my Heat shock response subset as a step of my strategy: temperature_condition is febrile; strain is 3D7.",
    });
    expect(routerPush).toHaveBeenCalledWith(chatUrl("conv-1"));
    expect(requested).toEqual([]);
  });

  it("names a subset whose filters it cannot list by its study alone", async () => {
    useEdaStore
      .getState()
      .applyAnalysisState(analysis({ numFilters: 1, numComputations: 0 }));
    render(<ExportStepButton conversationId="conv-1" />);
    await userEvent.click(screen.getByRole("button", { name: "Export as step" }));
    expect(useSessionStore.getState().pendingUserSubmission?.content).toBe(
      "Add the genes of my Heat shock response subset as a step of my strategy.",
    );
  });

  it("asks the chat to add the volcano cut and writes nothing itself", async () => {
    useEdaStore.getState().applyAnalysisState(analysis());
    useEdaStore.getState().applyViz(
      figure({
        effectSizeThreshold: 2,
        significanceThreshold: 0.01,
        effectDirection: "upOnly",
      }),
    );
    render(<ExportStepButton conversationId="conv-1" />);
    await userEvent.click(screen.getByRole("button", { name: "Export as step" }));
    expect(useSessionStore.getState().pendingUserSubmission).toEqual({
      conversationId: "conv-1",
      content:
        "Add the genes the volcano plot selects as a step of my strategy: Higher in febrile, |effect size| >= 2, Unadjusted p-value <= 0.01.",
    });
    expect(routerPush).toHaveBeenCalledWith(chatUrl("conv-1"));
    expect(requested).toEqual([]);
  });

  it("exports the volcano cut of a filtered comparison, never its subset", async () => {
    useEdaStore.getState().applyAnalysisState(
      analysis({
        numFilters: 1,
        filterSummaries: ["strain is one of 1037cl1, cl15cy1"],
      }),
    );
    useEdaStore.getState().applyViz(figure());
    render(<ExportStepButton conversationId="conv-1" />);
    await userEvent.click(screen.getByRole("button", { name: "Export as step" }));
    expect(useSessionStore.getState().pendingUserSubmission?.content).toBe(
      "Add the genes the volcano plot selects as a step of my strategy: Higher in either group, |effect size| >= 1, Unadjusted p-value <= 0.05.",
    );
  });
});
