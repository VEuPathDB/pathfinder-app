/**
 * @vitest-environment jsdom
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  act,
  fireEvent,
  render as renderBare,
  screen,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";

vi.mock("@/lib/components/charts/echartsRegistry", () => ({
  initChart: () => ({
    setOption: vi.fn(),
    resize: vi.fn(),
    dispose: vi.fn(),
    isDisposed: () => false,
  }),
}));

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";
import { server } from "../../../../../vitest.msw-setup";
import type { ReactElement, ReactNode } from "react";
import type { EdaViz } from "@strategist/shared";

import { useEdaStore } from "@/state/eda";
import { SharedAccessProvider } from "../../shared/sharedAccessContext";
import {
  ChatHelpersProvider,
  type ChatHelpers,
} from "../../runtime/chatHelpersContext";
import { DataEdaViz } from "./DataEdaViz";
import {
  EDA_ANALYSIS_STATE_FIXTURE,
  EDA_SCATTER_VIZ_FIXTURE,
  EDA_VOLCANO_VIZ_FIXTURE,
} from "./edaPartFixtures";

const STUB_CHAT = { messages: [], status: "ready" } as unknown as ChatHelpers;

function ChatWrapper({ children }: { children: ReactNode }) {
  return <ChatHelpersProvider value={STUB_CHAT}>{children}</ChatHelpersProvider>;
}

function render(ui: ReactElement) {
  return renderBare(ui, { wrapper: ChatWrapper });
}

beforeEach(() => {
  useEdaStore.getState().reset();
  useEdaStore.getState().applyAnalysisState(EDA_ANALYSIS_STATE_FIXTURE);
});

describe("DataEdaViz volcano", () => {
  it("names the plot in the figure title and draws the volcano", () => {
    render(<DataEdaViz data={EDA_VOLCANO_VIZ_FIXTURE} />);
    const title = screen.getByText("log2(Fold Change)");
    expect(title.tagName).toBe("FIGCAPTION");
    expect(screen.getByTestId("eda-viz-volcano")).toHaveAttribute("role", "img");
  });

  it("names both groups of the comparison under the title", () => {
    render(
      <DataEdaViz
        data={{
          ...EDA_VOLCANO_VIZ_FIXTURE,
          comparison: { groupA: ["24h pbm"], groupB: ["18h pbm", "36h pbm"] },
        }}
      />,
    );
    expect(screen.getByTestId("eda-viz-comparison").textContent).toBe(
      "Group A: 24h pbm - Group B: 18h pbm, 36h pbm",
    );
  });

  it("prints no comparison line for a plot that carries none", () => {
    render(<DataEdaViz data={EDA_VOLCANO_VIZ_FIXTURE} />);
    expect(screen.queryByTestId("eda-viz-comparison")).toBe(null);
    expect(screen.getByTestId("eda-viz-volcano").getAttribute("aria-label")).toMatch(
      /Higher in group B \(\d+\) and Higher in group A \(\d+\)$/,
    );
  });

  it("names each side of the volcano by its group's labels", () => {
    render(
      <DataEdaViz
        data={{
          ...EDA_VOLCANO_VIZ_FIXTURE,
          comparison: { groupA: ["24h pbm"], groupB: ["18h pbm", "36h pbm"] },
        }}
      />,
    );
    expect(screen.getByTestId("eda-viz-volcano").getAttribute("aria-label")).toMatch(
      /Higher in 18h pbm, 36h pbm \(\d+\) and Higher in 24h pbm \(\d+\)$/,
    );
  });

  it("links the analysis in the site explorer the thread's state names", () => {
    const chat = {
      messages: [
        {
          id: "m-1",
          role: "assistant",
          parts: [
            {
              type: "data-eda.analysis-state",
              data: {
                ...EDA_ANALYSIS_STATE_FIXTURE,
                analysisUrl:
                  "https://qa.plasmodb.org/plasmo.qa/app/workspace/analyses/DS_e973eadd57/a-1",
              },
            },
          ],
        },
      ],
      status: "ready",
    } as unknown as ChatHelpers;
    renderBare(
      <ChatHelpersProvider value={chat}>
        <DataEdaViz data={EDA_VOLCANO_VIZ_FIXTURE} />
      </ChatHelpersProvider>,
    );
    const link = screen.getByRole("link", { name: "Open analysis on PlasmoDB" });
    expect(link).toHaveAttribute(
      "href",
      "https://qa.plasmodb.org/plasmo.qa/app/workspace/analyses/DS_e973eadd57/a-1",
    );
    expect(link).toHaveAttribute("target", "_blank");
  });

  it("offers no site link when the thread names no page for the analysis", () => {
    render(<DataEdaViz data={EDA_VOLCANO_VIZ_FIXTURE} />);
    expect(screen.queryByRole("link", { name: "Open analysis on PlasmoDB" })).toBe(
      null,
    );
  });

  it("captions the figure with the compute's retained count on each side", () => {
    render(<DataEdaViz data={{ ...EDA_VOLCANO_VIZ_FIXTURE, totalPoints: 5511 }} />);
    expect(screen.getByTestId("figure-caption").textContent).toBe(
      "1 of 5,511 genes retained: 1 higher in group B; 0 higher in group A.",
    );
  });

  it("draws no divider, no card and no outer margin", () => {
    render(<DataEdaViz data={EDA_VOLCANO_VIZ_FIXTURE} />);
    expect(screen.getByTestId("figure").className).toBe("");
    expect(screen.getByTestId("data-eda-viz").className).not.toMatch(
      /\bborder\b|\brounded-md\b|\bbg-card\b/,
    );
  });

  it("reports the client selection on each side", () => {
    render(<DataEdaViz data={EDA_VOLCANO_VIZ_FIXTURE} />);
    expect(screen.getByTestId("eda-viz-volcano-selection").textContent).toBe(
      "1 gene selected at these thresholds: 1 higher in group B; 0 higher in group A",
    );
  });

  it("lists the selected gene beside the plot", () => {
    render(<DataEdaViz data={EDA_VOLCANO_VIZ_FIXTURE} />);
    expect(screen.getByTestId("eda-viz-volcano-genes-up")).toHaveTextContent(
      "PF3D7_0100200",
    );
    expect(screen.queryByTestId("eda-viz-volcano-genes-down")).toBe(null);
  });

  it("holds the gene ids in a closed disclosure that counts them", () => {
    render(<DataEdaViz data={EDA_VOLCANO_VIZ_FIXTURE} />);
    const summary = screen
      .getByText("Gene ids higher in group B (1)")
      .closest("summary");
    expect(summary).not.toBeNull();
    const details = summary?.closest("details") ?? null;
    expect(details?.open).toBe(false);
    expect(details).toContainElement(screen.getByTestId("eda-viz-volcano-genes-up"));
  });

  it("keeps the selection readout outside the disclosure", () => {
    render(<DataEdaViz data={EDA_VOLCANO_VIZ_FIXTURE} />);
    expect(screen.getByTestId("eda-viz-volcano-selection").closest("details")).toBe(
      null,
    );
  });

  it("draws the plot expanded and collapses on request", async () => {
    render(<DataEdaViz data={EDA_VOLCANO_VIZ_FIXTURE} />);
    expect(screen.getByTestId("eda-viz-volcano")).toHaveStyle({ height: "480px" });
    await userEvent.click(screen.getByRole("button", { name: "Collapse plot" }));
    expect(screen.getByTestId("eda-viz-volcano")).toHaveStyle({ height: "220px" });
    expect(screen.getByRole("button", { name: "Expand plot" })).toBeInTheDocument();
  });

  it("leads the caption with the sentence the model wrote", () => {
    render(
      <DataEdaViz
        data={{
          ...EDA_VOLCANO_VIZ_FIXTURE,
          totalPoints: 5511,
          caption: "Genes higher in febrile samples than in normal samples",
        }}
      />,
    );
    expect(screen.getByTestId("figure-caption").textContent).toBe(
      "Genes higher in febrile samples than in normal samples (1 of 5,511 genes retained: 1 higher in group B; 0 higher in group A).",
    );
  });

  it("puts the caption above the selection readout and the gene ids", () => {
    const { container } = render(<DataEdaViz data={EDA_VOLCANO_VIZ_FIXTURE} />);
    const caption = screen.getByTestId("figure-caption");
    const readout = screen.getByTestId("eda-viz-volcano-selection");
    const genes = screen.getByTestId("eda-viz-volcano-genes-up");
    expect(container.contains(caption)).toBe(true);
    expect(
      caption.compareDocumentPosition(readout) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeGreaterThan(0);
    expect(
      caption.compareDocumentPosition(genes) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeGreaterThan(0);
  });

  it("keeps the plot itself above the caption", () => {
    render(<DataEdaViz data={EDA_VOLCANO_VIZ_FIXTURE} />);
    const caption = screen.getByTestId("figure-caption");
    const plot = screen.getByTestId("eda-viz-volcano");
    expect(
      caption.compareDocumentPosition(plot) & Node.DOCUMENT_POSITION_PRECEDING,
    ).toBeGreaterThan(0);
  });

  it("hydrates the store so the tab shows the same plot", async () => {
    render(<DataEdaViz data={EDA_VOLCANO_VIZ_FIXTURE} />);
    await waitFor(() => {
      expect(useEdaStore.getState().viz["volcano"]?.retainedPoints).toBe(1);
    });
  });

  it("reports the point it could not plot", () => {
    render(<DataEdaViz data={EDA_VOLCANO_VIZ_FIXTURE} />);
    expect(screen.getByTestId("eda-viz-volcano-dropped")).toHaveTextContent(
      "1 point without a p-value was not plotted",
    );
  });

  it("keeps its own payload cut when another comparison updates the store", async () => {
    render(<DataEdaViz data={EDA_VOLCANO_VIZ_FIXTURE} />);
    await waitFor(() => {
      expect(useEdaStore.getState().viz["volcano"]).toBeDefined();
    });
    act(() => {
      useEdaStore
        .getState()
        .applyViz({ ...EDA_VOLCANO_VIZ_FIXTURE, effectSizeThreshold: 4 });
    });
    expect(screen.getByTestId("eda-viz-volcano-selection")).toHaveTextContent(
      "1 gene selected",
    );
    expect(screen.getByTestId("eda-viz-volcano-genes-up")).toBeInTheDocument();
  });
});

describe("DataEdaViz other charts", () => {
  it("draws the scatter and names both axes", () => {
    render(<DataEdaViz data={EDA_SCATTER_VIZ_FIXTURE} />);
    expect(screen.getByTestId("eda-viz-scatter")).toHaveAttribute(
      "aria-label",
      "Scatter plot of -log10(p-value) against log2(Fold Change), 2 points",
    );
  });

  it("counts the scatter points beside the plot", () => {
    render(<DataEdaViz data={EDA_SCATTER_VIZ_FIXTURE} />);
    expect(screen.getByTestId("eda-viz-scatter-count")).toHaveTextContent(
      "2 of 3 points plotted",
    );
  });

  it("puts the scatter count below the caption", () => {
    render(<DataEdaViz data={EDA_SCATTER_VIZ_FIXTURE} />);
    const caption = screen.getByTestId("figure-caption");
    const count = screen.getByTestId("eda-viz-scatter-count");
    expect(
      caption.compareDocumentPosition(count) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeGreaterThan(0);
  });

  it("drops a scatter point at p = 0 as well as one with no p-value", () => {
    render(
      <DataEdaViz
        data={{
          ...EDA_SCATTER_VIZ_FIXTURE,
          totalPoints: 4,
          points: [
            {
              pointId: "PF3D7_0100200",
              effectSize: 3.94437533216012,
              pValue: 1.95781599815607e-5,
              adjustedPValue: 0.000137772236907279,
              retained: true,
            },
            {
              pointId: "PF3D7_0100300",
              effectSize: -2.5,
              pValue: 0.001,
              adjustedPValue: 0.004,
              retained: true,
            },
            {
              pointId: "PF3D7_0100400",
              effectSize: 1.1,
              pValue: 0,
              adjustedPValue: 0,
              retained: true,
            },
            {
              pointId: "PF3D7_MIT04200",
              effectSize: -1.49447459261845,
              pValue: null,
              adjustedPValue: null,
              retained: false,
            },
          ],
        }}
      />,
    );
    expect(screen.getByTestId("eda-viz-scatter-count")).toHaveTextContent(
      "2 of 4 points plotted",
    );
    expect(screen.getByTestId("eda-viz-scatter")).toHaveAttribute(
      "aria-label",
      "Scatter plot of -log10(p-value) against log2(Fold Change), 2 points",
    );
    expect(screen.queryByTestId("eda-viz-scatter-dropped")).toBe(null);
  });

  it("says a bar plot cannot be drawn from a point cloud", () => {
    render(<DataEdaViz data={{ ...EDA_VOLCANO_VIZ_FIXTURE, chart: "bar" }} />);
    expect(screen.getByTestId("data-eda-viz-unsupported-chart")).toHaveTextContent(
      "bar plots are not available from this comparison",
    );
  });

  it("says the same for a histogram and a boxplot", () => {
    const { unmount } = render(
      <DataEdaViz data={{ ...EDA_VOLCANO_VIZ_FIXTURE, chart: "histogram" }} />,
    );
    expect(screen.getByTestId("data-eda-viz-unsupported-chart")).toHaveTextContent(
      "histogram plots are not available from this comparison",
    );
    unmount();
    render(<DataEdaViz data={{ ...EDA_VOLCANO_VIZ_FIXTURE, chart: "boxplot" }} />);
    expect(screen.getByTestId("data-eda-viz-unsupported-chart")).toHaveTextContent(
      "boxplot plots are not available from this comparison",
    );
  });

  it("says so when the payload carries no points at all", () => {
    render(<DataEdaViz data={{ ...EDA_VOLCANO_VIZ_FIXTURE, points: [] }} />);
    expect(screen.getByTestId("data-eda-viz-empty")).toHaveTextContent(
      "This comparison returned no points",
    );
    expect(screen.queryByTestId("eda-viz-volcano")).toBe(null);
  });
});

describe("DataEdaViz gene ids past the plot cap", () => {
  const KEPT = 4402;
  const PLOTTED = 4000;
  const ids = Array.from(
    { length: KEPT },
    (_, index) => `AAEL${String(index).padStart(6, "0")}`,
  );
  const capped: EdaViz = {
    ...EDA_VOLCANO_VIZ_FIXTURE,
    totalPoints: 6603,
    retainedPoints: KEPT,
    retainedUpIds: ids,
    retainedDownIds: [],
    points: ids.slice(0, PLOTTED).map((pointId) => ({
      pointId,
      effectSize: 2,
      pValue: 0.001,
      adjustedPValue: 0.01,
      retained: true,
    })),
  };

  it("counts and copies every retained id, not the plotted points", () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    render(<DataEdaViz data={capped} />);

    expect(screen.getByText("Gene ids higher in group B (4,402)")).toBeInTheDocument();
    expect(screen.getByTestId("eda-viz-volcano-selection")).toHaveTextContent(
      "4,402 genes selected at these thresholds: 4,402 higher in group B",
    );
    fireEvent.click(screen.getByTestId("eda-viz-copy-gene-ids-up"));
    const copied = (writeText.mock.calls[0]?.[0] as string).split(", ");
    expect([copied.length, copied[KEPT - 1]]).toEqual([KEPT, "AAEL004401"]);
  });
});

describe("the gene-id copy control", () => {
  it("copies every selected id, comma separated, without toggling the disclosure", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    render(<DataEdaViz data={EDA_VOLCANO_VIZ_FIXTURE} />);

    const details = screen
      .getByTestId("eda-viz-copy-gene-ids-up")
      .closest("details") as HTMLDetailsElement;
    expect(details.open).toBe(false);
    fireEvent.click(screen.getByTestId("eda-viz-copy-gene-ids-up"));

    expect(writeText).toHaveBeenCalledTimes(1);
    const copied = writeText.mock.calls[0]?.[0] as string;
    expect(copied).toBe("PF3D7_0100200");
    expect(details.open).toBe(false);
    expect(
      await screen.findByLabelText("Copy gene ids higher in group B"),
    ).toBeVisible();
  });
});

describe("DataEdaViz on a part an earlier version wrote", () => {
  const { retainedUpIds, retainedDownIds, ...withoutSides } = EDA_VOLCANO_VIZ_FIXTURE;
  const withoutRetainedIds = {
    ...withoutSides,
    retainedPointIds: [...retainedUpIds, ...retainedDownIds],
  };

  it("shows the stale-part notice and draws no plot", () => {
    expect(withoutRetainedIds.retainedPointIds).toEqual(["PF3D7_0100200"]);
    render(<DataEdaViz data={withoutRetainedIds} />);
    expect(screen.getByTestId("stale-part-notice")).toHaveTextContent(
      "A plot from an earlier version of Strategist can't be shown.",
    );
    expect(screen.queryByTestId("data-eda-viz")).toBeNull();
  });

  it("puts nothing from the part in the volcano store", async () => {
    render(<DataEdaViz data={withoutRetainedIds} />);
    await act(async () => {
      await Promise.resolve();
    });
    expect(useEdaStore.getState().viz).toEqual({});
  });
});

describe("DataEdaViz both sides of a comparison", () => {
  const up = Array.from({ length: 996 }, (_, i) => `UP${String(i).padStart(4, "0")}`);
  const down = Array.from(
    { length: 1138 },
    (_, i) => `DN${String(i).padStart(4, "0")}`,
  );
  const stages: EdaViz = {
    ...EDA_VOLCANO_VIZ_FIXTURE,
    totalPoints: 5571,
    retainedPoints: 2134,
    retainedUpIds: up,
    retainedDownIds: down,
    comparison: {
      groupA: ["Ring", "Early Trophozoite", "Late Trophozoite", "Schizont"],
      groupB: ["Gametocyte II", "Gametocyte V"],
    },
  };
  const SPLIT =
    "996 higher in Gametocyte II, Gametocyte V; 1,138 higher in Ring, Early Trophozoite, Late Trophozoite, Schizont";

  it("states the split by group label wherever it states the retained count", () => {
    render(<DataEdaViz data={stages} />);
    expect(screen.getByTestId("figure-caption").textContent).toBe(
      `2,134 of 5,571 genes retained: ${SPLIT}.`,
    );
    expect(screen.getByTestId("eda-viz-volcano-selection").textContent).toBe(
      `2,134 genes selected at these thresholds: ${SPLIT}`,
    );
  });

  it("offers the gene ids of each side apart, each with its own copy", () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    render(<DataEdaViz data={stages} />);
    expect(
      screen.getByText("Gene ids higher in Gametocyte II, Gametocyte V (996)"),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "Gene ids higher in Ring, Early Trophozoite, Late Trophozoite, Schizont (1,138)",
      ),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByTestId("eda-viz-copy-gene-ids-down"));
    const copied = (writeText.mock.calls[0]?.[0] as string).split(", ");
    expect([copied.length, copied[0]]).toEqual([1138, "DN0000"]);
  });
});

describe("DataEdaViz multi-plot batch, lazy artifact load, and gene links", () => {
  it("keeps the first plot open and collapses secondary plots in the same message", () => {
    const first: EdaViz = { ...EDA_VOLCANO_VIZ_FIXTURE, caption: "First comparison" };
    const second: EdaViz = { ...EDA_VOLCANO_VIZ_FIXTURE, caption: "Second comparison" };
    const chat = {
      messages: [
        {
          id: "m-1",
          role: "assistant",
          parts: [
            { type: "data-eda.viz", data: first },
            { type: "data-eda.viz", data: second },
          ],
        },
      ],
      status: "ready",
    } as unknown as ChatHelpers;

    renderBare(
      <ChatHelpersProvider value={chat}>
        <DataEdaViz data={first} />
        <DataEdaViz data={second} />
      </ChatHelpersProvider>,
    );

    expect(screen.getAllByTestId("eda-viz-volcano")).toHaveLength(1);
    const expandButton = screen.getByRole("button", { name: "Expand plot" });
    fireEvent.click(expandButton);
    expect(screen.getAllByTestId("eda-viz-volcano")).toHaveLength(2);
  });

  it("lazy-loads compact artifact points over the owner and shared routes", async () => {
    const compact: EdaViz = {
      ...EDA_VOLCANO_VIZ_FIXTURE,
      points: [],
      retainedUpIds: [],
      retainedDownIds: [],
      retainedUpCount: 1,
      retainedDownCount: 0,
      artifactId: "art-1",
    };
    const artifactBody = {
      artifactId: "art-1",
      points: EDA_VOLCANO_VIZ_FIXTURE.points,
      retainedUpIds: EDA_VOLCANO_VIZ_FIXTURE.retainedUpIds,
      retainedDownIds: EDA_VOLCANO_VIZ_FIXTURE.retainedDownIds,
    };
    server.use(
      http.get("http://localhost:3000/strategist/api/v1/eda/viz/art-1", () =>
        HttpResponse.json(artifactBody),
      ),
      http.get(
        "http://localhost:3000/strategist/api/v1/shared/tok-1/eda/viz/art-1",
        ({ request }) => {
          expect(request.headers.get("X-Share-Password")).toBe("pw-1");
          return HttpResponse.json(artifactBody);
        },
      ),
    );

    const ownerClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    const { unmount } = renderBare(
      <QueryClientProvider client={ownerClient}>
        <ChatHelpersProvider value={STUB_CHAT}>
          <DataEdaViz data={compact} />
        </ChatHelpersProvider>
      </QueryClientProvider>,
    );
    expect(screen.getByText("Loading plot points...")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByTestId("eda-viz-volcano")).toHaveAttribute("role", "img");
    });
    expect(useEdaStore.getState().vizHistory[0]?.points).toHaveLength(
      EDA_VOLCANO_VIZ_FIXTURE.points.length,
    );
    unmount();

    useEdaStore.getState().reset();
    useEdaStore.getState().applyAnalysisState(EDA_ANALYSIS_STATE_FIXTURE);
    const sharedClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    renderBare(
      <QueryClientProvider client={sharedClient}>
        <SharedAccessProvider value={{ token: "tok-1", password: "pw-1" }}>
          <ChatHelpersProvider value={STUB_CHAT}>
            <DataEdaViz data={compact} />
          </ChatHelpersProvider>
        </SharedAccessProvider>
      </QueryClientProvider>,
    );
    await waitFor(() => {
      expect(screen.getByTestId("eda-viz-volcano")).toHaveAttribute("role", "img");
    });
  });

  it("renders retained gene ids as links into the analysis site", () => {
    const withSite: EdaViz = { ...EDA_VOLCANO_VIZ_FIXTURE };
    const chat = {
      messages: [
        {
          id: "m-site",
          role: "assistant",
          parts: [
            {
              type: "data-eda.analysis-state",
              data: {
                ...EDA_ANALYSIS_STATE_FIXTURE,
                analysisUrl:
                  "https://qa.plasmodb.org/plasmo.qa/app/workspace/analyses/DS_e973eadd57/new",
              },
            },
            { type: "data-eda.viz", data: withSite },
          ],
        },
      ],
      status: "ready",
    } as unknown as ChatHelpers;

    renderBare(
      <ChatHelpersProvider value={chat}>
        <DataEdaViz data={withSite} />
      </ChatHelpersProvider>,
    );

    const summary = screen
      .getByText("Gene ids higher in group B (1)")
      .closest("summary");
    expect(summary).not.toBeNull();
    fireEvent.click(summary as HTMLElement);
    const link = screen.getByRole("link", { name: "PF3D7_0100200" });
    expect(link).toHaveAttribute(
      "href",
      "https://qa.plasmodb.org/plasmo.qa/app/record/gene/PF3D7_0100200",
    );
  });

  it("defers standalone rendering to its owning background task when paired", () => {
    const paired: EdaViz = { ...EDA_VOLCANO_VIZ_FIXTURE, taskId: "task-volcano" };
    const chat = {
      messages: [
        {
          id: "m-paired",
          role: "assistant",
          parts: [
            {
              type: "data-background-task-started",
              data: {
                taskId: "task-volcano",
                toolName: "run_study_comparison",
                estimatedDurationSeconds: 120,
              },
            },
            { type: "data-eda.viz", data: paired },
          ],
        },
      ],
      status: "ready",
    } as unknown as ChatHelpers;

    const { container } = renderBare(
      <ChatHelpersProvider value={chat}>
        <DataEdaViz data={paired} />
      </ChatHelpersProvider>,
    );
    expect(container.innerHTML).toBe("");

    renderBare(
      <ChatHelpersProvider value={chat}>
        <DataEdaViz data={paired} inlineForTask />
      </ChatHelpersProvider>,
    );
    expect(screen.getByTestId("data-eda-viz")).toBeInTheDocument();
  });
});
