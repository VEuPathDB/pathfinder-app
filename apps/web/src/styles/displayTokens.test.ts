import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

import { composite, contrast, hslToRgb, type Rgb } from "@/lib/color/contrast";

const CSS = readFileSync(
  fileURLToPath(new URL("./globals.css", import.meta.url)),
  "utf8",
);

function blockBody(opener: string): string {
  const start = CSS.indexOf(opener);
  if (start < 0) throw new Error(`globals.css has no "${opener}"`);
  return CSS.slice(start + opener.length, CSS.indexOf("}", start));
}

function tokenFrom(source: string, name: string): Rgb {
  const match = source.match(
    new RegExp(`--${name}:\\s*([\\d.]+)\\s+([\\d.]+)%\\s+([\\d.]+)%\\s*;`),
  );
  const [, h, s, l] = match ?? [];
  if (h === undefined || s === undefined || l === undefined) {
    throw new Error(`token --${name} missing from block`);
  }
  return hslToRgb(Number(h), Number(s), Number(l));
}

const LIGHT = blockBody(":root {");
const DARK = blockBody(':root[data-theme="dark"] {');
const HIGH_LIGHT = blockBody(':root[data-contrast="high"] {');
const HIGH_DARK = blockBody(':root[data-theme="dark"][data-contrast="high"] {');
const CB_LIGHT = blockBody(':root[data-palette="colorblind"] {');
const CB_DARK = blockBody(':root[data-theme="dark"][data-palette="colorblind"] {');

const AAA_TEXT = 7;
const AA_TEXT = 4.5;
const AA_NON_TEXT = 3;

describe("high contrast mode tokens meet WCAG AAA", () => {
  for (const [label, block] of [
    ["light high contrast", HIGH_LIGHT],
    ["dark high contrast", HIGH_DARK],
  ] as const) {
    it(`meets AAA text and AA border contrast in ${label}`, () => {
      const bg = tokenFrom(block, "background");
      const muted = tokenFrom(block, "muted");
      const fg = tokenFrom(block, "foreground");
      const mutedFg = tokenFrom(block, "muted-foreground");
      const border = tokenFrom(block, "border");

      expect(contrast(fg, bg)).toBeGreaterThanOrEqual(AAA_TEXT);
      expect(contrast(mutedFg, bg)).toBeGreaterThanOrEqual(AAA_TEXT);
      expect(contrast(mutedFg, muted)).toBeGreaterThanOrEqual(AAA_TEXT);
      expect(contrast(border, bg)).toBeGreaterThanOrEqual(AA_NON_TEXT);
    });
  }
});

describe("color-vision-safe palette tokens meet WCAG AA", () => {
  for (const [label, base, cb] of [
    ["light colorblind", LIGHT, CB_LIGHT],
    ["dark colorblind", DARK, CB_DARK],
  ] as const) {
    it(`meets AA status text contrast in ${label}`, () => {
      for (const surfaceName of ["background", "card", "muted"] as const) {
        const surface = tokenFrom(base, surfaceName);
        for (const status of ["destructive", "success", "warning"] as const) {
          const color = tokenFrom(cb, status);
          expect(contrast(color, surface)).toBeGreaterThanOrEqual(AA_TEXT);
          expect(
            contrast(color, composite(color, surface, 0.15)),
          ).toBeGreaterThanOrEqual(AA_TEXT);
        }
      }
      expect(cb).toContain("--kind-leaf:");
      expect(cb).toContain("--kind-combine:");
      expect(cb).toContain("--kind-transform:");
    });
  }
});

describe("theme color-scheme and prose dark-mode token mapping", () => {
  it("declares native color-scheme light and dark on the root theme blocks", () => {
    expect(LIGHT).toContain("color-scheme: light;");
    expect(DARK).toContain("color-scheme: dark;");
  });

  it("maps Tailwind Typography .prose variables to semantic surface and text tokens", () => {
    const prose = blockBody(".prose {");
    for (const expected of [
      "--tw-prose-body: hsl(var(--foreground));",
      "--tw-prose-headings: hsl(var(--foreground));",
      "--tw-prose-bold: hsl(var(--foreground));",
      "--tw-prose-links: hsl(var(--primary));",
      "--tw-prose-code: hsl(var(--foreground));",
      "--tw-prose-pre-code: hsl(var(--foreground));",
      "--tw-prose-pre-bg: hsl(var(--muted));",
      "--tw-prose-th-borders: hsl(var(--border));",
      "--tw-prose-td-borders: hsl(var(--border) / 0.7);",
    ]) {
      expect(prose).toContain(expected);
    }
  });
});
