/**
 * @vitest-environment jsdom
 */
import { describe, expect, it, vi } from "vitest";
import { act, render } from "@testing-library/react";

const { setOption } = vi.hoisted(() => ({ setOption: vi.fn() }));
vi.mock("./echartsRegistry", () => ({
  initChart: () => ({
    setOption,
    resize: vi.fn(),
    dispose: vi.fn(),
    isDisposed: () => false,
  }),
}));

import { VolcanoChart } from "./VolcanoChart";
import { VOLCANO_POINT_SAMPLE } from "@/lib/eda/__fixtures__/volcanoSample";

const flush = () =>
  act(async () => {
    await new Promise<void>((resolve) => setTimeout(resolve, 0));
  });

const props = {
  points: VOLCANO_POINT_SAMPLE,
  thresholds: {
    effectSizeThreshold: 1,
    significanceThreshold: 0.05,
    direction: "upAndDown" as const,
  },
  effectSizeLabel: "log2(Fold Change)",
  height: 280,
  testId: "eda-viz-volcano",
};

describe("VolcanoChart", () => {
  it("hands ECharts three scatter series and one mark-line series", async () => {
    render(<VolcanoChart {...props} />);
    await flush();
    const option = setOption.mock.calls[0]?.[0] as {
      series: { type: string; name: string }[];
    };
    expect(option.series.map((s) => s.type)).toEqual([
      "scatter",
      "scatter",
      "scatter",
      "line",
    ]);
    expect(option.series[3]?.name).toBe("Thresholds");
  });

  it("names the gene and both coordinates in the point tooltip", async () => {
    render(<VolcanoChart {...props} />);
    await flush();
    const option = setOption.mock.calls[0]?.[0] as {
      tooltip: { formatter: (params: unknown) => string };
    };
    expect(
      option.tooltip.formatter({ value: [3.94437533216012, 3.8607, "PF3D7_0100200"] }),
    ).toBe("PF3D7_0100200<br/>effect 3.944<br/>-log10(p) 3.86");
  });

  it("escapes the gene id it writes into the tooltip", async () => {
    setOption.mockClear();
    render(<VolcanoChart {...props} />);
    await flush();
    const option = setOption.mock.calls[0]?.[0] as {
      tooltip: { formatter: (params: unknown) => string };
    };
    expect(option.tooltip.formatter({ value: [1, 2, "<i>PF3D7_0100200</i>"] })).toBe(
      "&lt;i&gt;PF3D7_0100200&lt;/i&gt;<br/>effect 1.000<br/>-log10(p) 2.00",
    );
  });

  it("says how many points it could not plot", () => {
    const { getByTestId } = render(<VolcanoChart {...props} />);
    expect(getByTestId("eda-viz-volcano-dropped")).toHaveTextContent(
      "1 point without a p-value was not plotted",
    );
  });

  it("updates series colors immediately when colorblind palette toggles", async () => {
    document.documentElement.style.setProperty("--chart-positive", "160 65% 27%");
    document.documentElement.style.setProperty("--chart-negative", "355 70% 45%");
    setOption.mockClear();

    render(<VolcanoChart {...props} />);
    await flush();
    const before = setOption.mock.calls.at(-1)?.[0] as {
      series: { itemStyle?: { color?: string } }[];
    };
    expect(before.series[1]?.itemStyle?.color).toBe("hsl(160, 65%, 27%)");
    expect(before.series[2]?.itemStyle?.color).toBe("hsl(355, 70%, 45%)");

    await act(async () => {
      document.documentElement.setAttribute("data-palette", "colorblind");
      document.documentElement.style.setProperty("--chart-positive", "205 100% 34%");
      document.documentElement.style.setProperty("--chart-negative", "25 100% 37%");
      await new Promise((resolve) => setTimeout(resolve, 0));
    });
    await flush();

    const after = setOption.mock.calls.at(-1)?.[0] as {
      series: { itemStyle?: { color?: string } }[];
    };
    expect(after.series[1]?.itemStyle?.color).toBe("hsl(205, 100%, 34%)");
    expect(after.series[2]?.itemStyle?.color).toBe("hsl(25, 100%, 37%)");

    document.documentElement.removeAttribute("data-palette");
    document.documentElement.style.removeProperty("--chart-positive");
    document.documentElement.style.removeProperty("--chart-negative");
  });
});
