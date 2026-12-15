/**
 * @vitest-environment jsdom
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import type { EdaViz } from "@strategist/shared";

vi.mock("@/lib/components/charts/echartsRegistry", () => ({
  initChart: () => ({
    setOption: vi.fn(),
    resize: vi.fn(),
    dispose: vi.fn(),
    isDisposed: () => false,
  }),
}));

import { useEdaStore } from "@/state/eda";
import { VolcanoPanel } from "./VolcanoPanel";

const KEPT = 4402;
const PLOTTED = 4000;
const IDS = Array.from(
  { length: KEPT },
  (_, index) => `AAEL${String(index).padStart(6, "0")}`,
);

const CAPPED: EdaViz = {
  datasetId: "DS_vb_dhc",
  analysisId: "a-1",
  chart: "volcano",
  effectSizeLabel: "log2(Fold Change)",
  effectSizeThreshold: 1,
  significanceThreshold: 0.05,
  effectDirection: "upAndDown",
  totalPoints: 6603,
  retainedPoints: KEPT,
  retainedUpIds: IDS,
  retainedDownIds: [],
  points: IDS.slice(0, PLOTTED).map((pointId) => ({
    pointId,
    effectSize: 2,
    pValue: 0.001,
    adjustedPValue: 0.01,
    retained: true,
  })),
};

beforeEach(() => {
  useEdaStore.getState().reset();
});

describe("VolcanoPanel past the plot cap", () => {
  it("counts every retained gene at the plot's own cut", () => {
    render(<VolcanoPanel payload={CAPPED} />);
    expect(screen.getByTestId("eda-volcano-selection").textContent).toBe(
      "4,402 genes selected (4,402 higher in group B; 0 higher in group A), 4,402 of 6,603 retained by the comparison",
    );
    expect(screen.getByTestId("eda-volcano-readout-cap").textContent).toMatch(
      /of 4,402 selected genes are listed\.$/,
    );
  });

  it("reads the plotted points at another cut", () => {
    useEdaStore.setState({
      volcanoThresholds: {
        effectSizeThreshold: 3,
        significanceThreshold: 0.05,
        direction: "upAndDown",
      },
    });
    render(<VolcanoPanel payload={CAPPED} />);
    expect(screen.getByTestId("eda-volcano-selection").textContent).toBe(
      "0 genes selected (0 higher in group B; 0 higher in group A), 4,402 of 6,603 retained by the comparison",
    );
  });
});

describe("VolcanoPanel side filters, copy ids, and gene links", () => {
  const MIXED: EdaViz = {
    ...CAPPED,
    comparison: { groupA: ["Egg"], groupB: ["Cercariae"] },
    retainedPoints: 2,
    totalPoints: 10,
    retainedUpIds: ["UP_GENE_1"],
    retainedDownIds: ["DN_GENE_1"],
    points: [
      {
        pointId: "UP_GENE_1",
        effectSize: 2.5,
        pValue: 0.001,
        adjustedPValue: 0.01,
        retained: true,
      },
      {
        pointId: "DN_GENE_1",
        effectSize: -2.5,
        pValue: 0.002,
        adjustedPValue: 0.02,
        retained: true,
      },
    ],
  };

  it("filters rows by side, copies filtered ids, and links genes to the analysis site", () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    useEdaStore.getState().applyAnalysisState({
      siteId: "plasmodb",
      datasetId: "DS_vb_dhc",
      studyId: "STUDY_vb",
      analysisId: "a-1",
      revision: 1,
      studyDisplayName: "Study",
      displayName: "Analysis",
      numFilters: 0,
      numComputations: 1,
      filters: [],
      filterSummaries: [],
      entityCounts: [],
      canExportRows: true,
      analysisUrl:
        "https://qa.plasmodb.org/plasmo.qa/app/workspace/analyses/DS_vb_dhc/a-1",
    });

    render(<VolcanoPanel payload={MIXED} />);
    expect(screen.getByTestId("eda-volcano-gene-UP_GENE_1")).toBeInTheDocument();
    expect(screen.getByTestId("eda-volcano-gene-DN_GENE_1")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "UP_GENE_1" })).toHaveAttribute(
      "href",
      "https://qa.plasmodb.org/plasmo.qa/app/record/gene/UP_GENE_1",
    );

    fireEvent.click(screen.getByRole("button", { name: "Higher in Egg (1)" }));
    expect(screen.queryByTestId("eda-volcano-gene-UP_GENE_1")).toBeNull();
    expect(screen.getByTestId("eda-volcano-gene-DN_GENE_1")).toBeInTheDocument();

    fireEvent.click(screen.getByTestId("eda-volcano-copy"));
    expect(writeText).toHaveBeenCalledWith("DN_GENE_1");
  });
});
