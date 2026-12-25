"use client";

import { useRef, useState } from "react";
import { useIsomorphicLayoutEffect } from "usehooks-ts";
import type { EChartsType } from "echarts/core";
import type { EChartsOption } from "echarts";

import { useChartThemeVersion } from "./chartTheme";

let registryPromise: Promise<{ initChart: (node: HTMLElement) => EChartsType }> | null =
  null;

function loadEchartsRegistry() {
  registryPromise ??= import("./echartsRegistry");
  return registryPromise;
}

export interface EChartProps {
  option: EChartsOption;
  height: number;
  ariaLabel: string;
  testId: string;
}

export function EChart({ option, height, ariaLabel, testId }: EChartProps) {
  const themeVersion = useChartThemeVersion();
  const [instance, setInstance] = useState<EChartsType | null>(null);
  const [applied, setApplied] = useState<EChartsOption | null>(null);
  const latestOption = useRef(option);
  useIsomorphicLayoutEffect(() => {
    latestOption.current = option;
  }, [option]);

  // The ref callback closes over setters only, so its identity is stable and
  // React never re-attaches it.
  const [mount] = useState(() => (node: HTMLDivElement | null) => {
    if (node === null) return undefined;
    let cancelled = false;
    let chart: EChartsType | null = null;
    let observer: ResizeObserver | null = null;
    let rafId: number | null = null;

    void loadEchartsRegistry().then(({ initChart }) => {
      if (cancelled) return;
      const initialized = initChart(node);
      chart = initialized;
      const initialOption = latestOption.current;
      initialized.setOption(initialOption, { notMerge: true });
      setApplied(initialOption);
      setInstance(initialized);
      observer = new ResizeObserver(() => {
        if (rafId !== null) return;
        rafId = requestAnimationFrame(() => {
          rafId = null;
          if (!initialized.isDisposed()) initialized.resize();
        });
      });
      observer.observe(node);
    });

    return () => {
      cancelled = true;
      if (rafId !== null) cancelAnimationFrame(rafId);
      observer?.disconnect();
      chart?.dispose();
      setInstance(null);
      setApplied(null);
    };
  });

  if (instance !== null && applied !== option) {
    setApplied(option);
    queueMicrotask(() => {
      if (!instance.isDisposed()) instance.setOption(option, { notMerge: true });
    });
  }

  return (
    <div
      key={themeVersion}
      ref={mount}
      data-testid={testId}
      role="img"
      aria-label={ariaLabel}
      style={{ height }}
      className="w-full"
    />
  );
}
