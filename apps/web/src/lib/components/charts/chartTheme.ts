import { useSyncExternalStore } from "react";

import { hslFromTriple } from "@/lib/color/hsl";

import { UNRESOLVED_SERIES_COLOR } from "./unresolved";

export interface ChartTokens {
  series: string[];
  positive: string;
  negative: string;
  foreground: string;
  mutedForeground: string;
  border: string;
  card: string;
  background: string;
  fontScale: number;
}

/** An unresolved ink role inherits the color of the text around the chart. */
const UNRESOLVED_INK = "currentColor";

/** An unresolved surface role paints nothing. */
const UNRESOLVED_SURFACE = "transparent";

const SERIES_VARS = [
  "--chart-1",
  "--chart-2",
  "--chart-3",
  "--chart-4",
  "--chart-5",
  "--chart-6",
];

export const CHART_TOKEN_FALLBACKS: ChartTokens = {
  series: SERIES_VARS.map(() => UNRESOLVED_SERIES_COLOR),
  positive: UNRESOLVED_SERIES_COLOR,
  negative: UNRESOLVED_SERIES_COLOR,
  foreground: UNRESOLVED_INK,
  mutedForeground: UNRESOLVED_INK,
  border: UNRESOLVED_INK,
  card: UNRESOLVED_SURFACE,
  background: UNRESOLVED_SURFACE,
  fontScale: 1,
};

export function readFontScale(): number {
  if (typeof document === "undefined") return 1;
  const inline = document.documentElement.style.fontSize.trim();
  if (inline.endsWith("%")) {
    const pct = Number.parseFloat(inline);
    if (Number.isFinite(pct) && pct > 0) return pct / 100;
  }
  const computed = Number.parseFloat(
    getComputedStyle(document.documentElement).fontSize,
  );
  if (Number.isFinite(computed) && computed > 0) return computed / 16;
  return 1;
}

function resolve(
  style: CSSStyleDeclaration | null,
  variable: string,
  fallback: string,
): string {
  if (style === null) return fallback;
  const raw = style.getPropertyValue(variable).trim();
  return raw === "" ? fallback : hslFromTriple(raw);
}

export function readChartTokens(): ChartTokens {
  const style =
    typeof document === "undefined" ? null : getComputedStyle(document.documentElement);
  return {
    series: SERIES_VARS.map((variable) =>
      resolve(style, variable, UNRESOLVED_SERIES_COLOR),
    ),
    positive: resolve(style, "--chart-positive", CHART_TOKEN_FALLBACKS.positive),
    negative: resolve(style, "--chart-negative", CHART_TOKEN_FALLBACKS.negative),
    foreground: resolve(style, "--foreground", CHART_TOKEN_FALLBACKS.foreground),
    mutedForeground: resolve(
      style,
      "--muted-foreground",
      CHART_TOKEN_FALLBACKS.mutedForeground,
    ),
    border: resolve(style, "--border", CHART_TOKEN_FALLBACKS.border),
    card: resolve(style, "--card", CHART_TOKEN_FALLBACKS.card),
    background: resolve(style, "--background", CHART_TOKEN_FALLBACKS.background),
    fontScale: readFontScale(),
  };
}

let themeVersion = 0;
let lastObservedSig = "";
const themeListeners = new Set<() => void>();
let rootObserver: MutationObserver | null = null;
let cachedSignature = "";
let cachedTokens: ChartTokens = CHART_TOKEN_FALLBACKS;

function visualThemeSignature(): string {
  if (typeof document === "undefined") return "";
  const root = document.documentElement;
  const style = root.style;
  return [
    root.getAttribute("data-theme") ?? "",
    root.getAttribute("data-contrast") ?? "",
    root.getAttribute("data-palette") ?? "",
    style.fontSize,
    style.getPropertyValue("--chart-positive"),
    style.getPropertyValue("--chart-negative"),
    style.getPropertyValue("--chart-1"),
    style.getPropertyValue("--primary"),
  ].join("|");
}

function subscribeThemeChanges(listener: () => void): () => void {
  themeListeners.add(listener);
  if (
    typeof document !== "undefined" &&
    typeof MutationObserver !== "undefined" &&
    rootObserver === null
  ) {
    lastObservedSig = visualThemeSignature();
    rootObserver = new MutationObserver(() => {
      const nextSig = visualThemeSignature();
      if (nextSig === lastObservedSig) return;
      lastObservedSig = nextSig;
      themeVersion += 1;
      for (const fn of themeListeners) fn();
    });
    rootObserver.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-theme", "data-contrast", "data-palette", "style"],
    });
  }
  return () => {
    themeListeners.delete(listener);
    if (themeListeners.size === 0 && rootObserver !== null) {
      rootObserver.disconnect();
      rootObserver = null;
    }
  };
}

function getThemeVersion(): number {
  return themeVersion;
}

function getServerThemeVersion(): number {
  return 0;
}

function themeSignature(): string {
  return `${String(themeVersion)}|${visualThemeSignature()}`;
}

function getCachedChartTokens(): ChartTokens {
  if (typeof document === "undefined") return CHART_TOKEN_FALLBACKS;
  const sig = themeSignature();
  if (sig !== cachedSignature) {
    cachedTokens = readChartTokens();
    cachedSignature = sig;
  }
  return cachedTokens;
}

function getServerChartTokens(): ChartTokens {
  return CHART_TOKEN_FALLBACKS;
}

function getIsDarkTheme(): boolean {
  if (typeof document === "undefined") return false;
  return document.documentElement.getAttribute("data-theme") === "dark";
}

function getServerDarkTheme(): boolean {
  return false;
}

/** Re-renders chart callers whenever document theme, contrast, palette, or root scale changes. */
export function useChartThemeVersion(): number {
  return useSyncExternalStore(
    subscribeThemeChanges,
    getThemeVersion,
    getServerThemeVersion,
  );
}

/** Returns the live `ChartTokens`, invalidating whenever theme or palette attributes change. */
export function useChartTokens(): ChartTokens {
  return useSyncExternalStore(
    subscribeThemeChanges,
    getCachedChartTokens,
    getServerChartTokens,
  );
}

/** Subscribes to whether `[data-theme="dark"]` is currently active on the root element. */
export function useIsDarkTheme(): boolean {
  return useSyncExternalStore(
    subscribeThemeChanges,
    getIsDarkTheme,
    getServerDarkTheme,
  );
}

export interface ChartTheme {
  color: string[];
  backgroundColor: string;
  textStyle: { color: string; fontFamily: string; fontSize: number };
  valueAxis: {
    axisLine: { lineStyle: { color: string } };
    axisLabel: { color: string; fontSize: number };
    nameTextStyle: { color: string; fontSize: number };
    splitLine: { lineStyle: { color: string; type: "dashed" } };
  };
  categoryAxis: {
    axisLine: { lineStyle: { color: string } };
    axisLabel: { color: string; fontSize: number };
    nameTextStyle: { color: string; fontSize: number };
    splitLine: { show: boolean };
  };
  tooltip: {
    backgroundColor: string;
    borderColor: string;
    borderWidth: number;
    padding: [number, number];
    textStyle: { color: string; fontSize: number };
  };
  legend: {
    itemGap: number;
    textStyle: { color: string; fontSize: number };
  };
}

export function buildChartTheme(tokens: ChartTokens): ChartTheme {
  const fontSize = Math.round(12 * tokens.fontScale);
  return {
    color: tokens.series,
    backgroundColor: "transparent",
    textStyle: {
      color: tokens.foreground,
      fontFamily: "var(--font-sans)",
      fontSize,
    },
    valueAxis: {
      axisLine: { lineStyle: { color: tokens.border } },
      axisLabel: { color: tokens.mutedForeground, fontSize },
      nameTextStyle: { color: tokens.mutedForeground, fontSize },
      splitLine: { lineStyle: { color: tokens.border, type: "dashed" } },
    },
    categoryAxis: {
      axisLine: { lineStyle: { color: tokens.border } },
      axisLabel: { color: tokens.mutedForeground, fontSize },
      nameTextStyle: { color: tokens.mutedForeground, fontSize },
      splitLine: { show: false },
    },
    tooltip: {
      backgroundColor: tokens.card,
      borderColor: tokens.border,
      borderWidth: 1,
      padding: [8, 10],
      textStyle: { color: tokens.foreground, fontSize },
    },
    legend: {
      itemGap: 14,
      textStyle: { color: tokens.mutedForeground, fontSize },
    },
  };
}
