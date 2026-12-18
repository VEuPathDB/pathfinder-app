export const TEXT_SCALE_PRESETS = [90, 100, 115, 130, 150, 200] as const;
export const MIN_TEXT_SCALE = 80;
export const MAX_TEXT_SCALE = 200;
export const TEXT_SCALE_STEP = 5;
export const DEFAULT_TEXT_SCALE = 100;

export function clampTextScale(value: number): number {
  if (!Number.isFinite(value)) return DEFAULT_TEXT_SCALE;
  return Math.min(MAX_TEXT_SCALE, Math.max(MIN_TEXT_SCALE, Math.round(value)));
}

export const CONTENT_WIDTHS = ["standard", "wide", "full"] as const;
export type ContentWidth = (typeof CONTENT_WIDTHS)[number];
export const DEFAULT_CONTENT_WIDTH: ContentWidth = "wide";

export const CONTENT_WIDTH_LABELS: Record<ContentWidth, string> = {
  standard: "Standard",
  wide: "Wide",
  full: "Full width",
};

const CONTENT_WIDTH_CSS: Record<ContentWidth, string> = {
  standard: "48rem",
  wide: "64rem",
  full: "100%",
};

export const THEME_MODES = ["light", "dark", "system"] as const;
export type ThemeMode = (typeof THEME_MODES)[number];
export const DEFAULT_THEME_MODE: ThemeMode = "light";

export const CONTRAST_MODES = ["normal", "high"] as const;
export type ContrastMode = (typeof CONTRAST_MODES)[number];
export const DEFAULT_CONTRAST_MODE: ContrastMode = "normal";

export const COLOR_PALETTES = ["default", "colorblind"] as const;
export type ColorPalette = (typeof COLOR_PALETTES)[number];
export const DEFAULT_COLOR_PALETTE: ColorPalette = "default";

export function applyTextScale(scale: number): void {
  if (typeof document === "undefined") return;
  document.documentElement.style.fontSize = `${clampTextScale(scale)}%`;
}

export function applyContentWidth(width: ContentWidth): void {
  if (typeof document === "undefined") return;
  document.documentElement.style.setProperty(
    "--thread-max-width",
    CONTENT_WIDTH_CSS[width],
  );
}

let activeMediaQuery: MediaQueryList | null = null;
let activeMediaListener: ((event: MediaQueryListEvent) => void) | null = null;

function setDarkAttribute(dark: boolean): void {
  if (typeof document === "undefined") return;
  if (dark) {
    document.documentElement.setAttribute("data-theme", "dark");
  } else {
    document.documentElement.removeAttribute("data-theme");
  }
}

export function applyThemeMode(mode: ThemeMode): void {
  if (typeof document === "undefined") return;
  if (activeMediaQuery !== null && activeMediaListener !== null) {
    activeMediaQuery.removeEventListener("change", activeMediaListener);
    activeMediaQuery = null;
    activeMediaListener = null;
  }
  if (mode === "system") {
    const query =
      typeof window !== "undefined" && typeof window.matchMedia === "function"
        ? window.matchMedia("(prefers-color-scheme: dark)")
        : null;
    setDarkAttribute(query?.matches ?? false);
    if (query !== null) {
      const onChange = (event: MediaQueryListEvent) => {
        setDarkAttribute(event.matches);
      };
      query.addEventListener("change", onChange);
      activeMediaQuery = query;
      activeMediaListener = onChange;
    }
    return;
  }
  setDarkAttribute(mode === "dark");
}

export function applyContrastMode(mode: ContrastMode): void {
  if (typeof document === "undefined") return;
  if (mode === "high") {
    document.documentElement.setAttribute("data-contrast", "high");
  } else {
    document.documentElement.removeAttribute("data-contrast");
  }
}

export function applyColorPalette(palette: ColorPalette): void {
  if (typeof document === "undefined") return;
  if (palette === "colorblind") {
    document.documentElement.setAttribute("data-palette", "colorblind");
  } else {
    document.documentElement.removeAttribute("data-palette");
  }
}
