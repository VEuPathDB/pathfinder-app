import type { ModelProvider, ReasoningEffort } from "@strategist/shared";
import { modelProviderSchema } from "@strategist/shared/generated/zod/modelProviderSchema";
import { reasoningEffortSchema } from "@strategist/shared/generated/zod/reasoningEffortSchema";
import { z } from "zod";
import { pickableOnly, type PickableRole } from "@/lib/models/phaseRoles";
import {
  applyColorPalette,
  applyContrastMode,
  applyContentWidth,
  applyTextScale,
  applyThemeMode,
  clampTextScale,
  COLOR_PALETTES,
  type ColorPalette,
  CONTENT_WIDTHS,
  type ContentWidth,
  CONTRAST_MODES,
  type ContrastMode,
  DEFAULT_COLOR_PALETTE,
  DEFAULT_CONTENT_WIDTH,
  DEFAULT_CONTRAST_MODE,
  DEFAULT_TEXT_SCALE,
  DEFAULT_THEME_MODE,
  MAX_TEXT_SCALE,
  MIN_TEXT_SCALE,
  THEME_MODES,
  type ThemeMode,
} from "@/lib/displaySettings";
import { createPersistedStore } from "./middleware";
import { useLeftSidebarStore, useRightRailStore } from "./useRightRailStore";

export type PhaseModelMap = Partial<Record<PickableRole, string>>;
export type PhaseReasoningMap = Partial<Record<PickableRole, ReasoningEffort>>;

interface SettingsState {
  showRawToolCalls: boolean;
  showTokenUsage: boolean;
  deleteFromWdk: boolean;
  firstRunHintDismissed: boolean;
  codeExecutionEnabled: boolean;
  planExecuteEnabled: boolean;
  planExecuteProvider: ModelProvider | null;
  phaseModels: PhaseModelMap;
  phaseReasoning: PhaseReasoningMap;
  textScale: number;
  contentWidth: ContentWidth;
  theme: ThemeMode;
  contrast: ContrastMode;
  colorPalette: ColorPalette;

  setShowRawToolCalls: (show: boolean) => void;
  setShowTokenUsage: (show: boolean) => void;
  setDeleteFromWdk: (v: boolean) => void;
  setCodeExecutionEnabled: (enabled: boolean) => void;
  setPlanExecuteEnabled: (enabled: boolean) => void;
  setPlanExecuteProvider: (provider: ModelProvider | null) => void;
  setTextScale: (scale: number) => void;
  setContentWidth: (width: ContentWidth) => void;
  setTheme: (theme: ThemeMode) => void;
  setContrast: (contrast: ContrastMode) => void;
  setColorPalette: (palette: ColorPalette) => void;
  dismissFirstRunHint: () => void;
  setPhaseModel: (role: PickableRole, id: string | null) => void;
  setPhaseReasoning: (role: PickableRole, effort: ReasoningEffort | null) => void;
  applyPhasePreset: (models: PhaseModelMap, reasoning: PhaseReasoningMap) => void;
  resetToDefaults: () => void;
}

const DEFAULTS = {
  showRawToolCalls: false,
  showTokenUsage: false,
  deleteFromWdk: false,
  firstRunHintDismissed: false,
  codeExecutionEnabled: true,
  planExecuteEnabled: false,
  planExecuteProvider: null as ModelProvider | null,
  phaseModels: {} as PhaseModelMap,
  phaseReasoning: {} as PhaseReasoningMap,
  textScale: DEFAULT_TEXT_SCALE,
  contentWidth: DEFAULT_CONTENT_WIDTH,
  theme: DEFAULT_THEME_MODE,
  contrast: DEFAULT_CONTRAST_MODE,
  colorPalette: DEFAULT_COLOR_PALETTE,
};

// The fields a browser keeps. A stored pick for a role the researcher cannot
// pick is dropped when the fields are read back.
const storedSettings = z.object({
  showRawToolCalls: z.boolean().default(DEFAULTS.showRawToolCalls),
  showTokenUsage: z.boolean().default(DEFAULTS.showTokenUsage),
  deleteFromWdk: z.boolean().default(DEFAULTS.deleteFromWdk),
  firstRunHintDismissed: z.boolean().default(DEFAULTS.firstRunHintDismissed),
  codeExecutionEnabled: z.boolean().catch(DEFAULTS.codeExecutionEnabled),
  planExecuteEnabled: z.boolean().catch(DEFAULTS.planExecuteEnabled),
  planExecuteProvider: modelProviderSchema
    .nullable()
    .catch(DEFAULTS.planExecuteProvider),
  phaseModels: z.record(z.string(), z.string()).transform(pickableOnly).default({}),
  phaseReasoning: z
    .record(z.string(), reasoningEffortSchema)
    .transform(pickableOnly)
    .default({}),
  textScale: z
    .number()
    .int()
    .min(MIN_TEXT_SCALE)
    .max(MAX_TEXT_SCALE)
    .catch(DEFAULTS.textScale),
  contentWidth: z.enum(CONTENT_WIDTHS).catch(DEFAULTS.contentWidth),
  theme: z.enum(THEME_MODES).catch(DEFAULTS.theme),
  contrast: z.enum(CONTRAST_MODES).catch(DEFAULTS.contrast),
  colorPalette: z.enum(COLOR_PALETTES).catch(DEFAULTS.colorPalette),
});

function withoutKey<V>(
  map: Partial<Record<PickableRole, V>>,
  key: PickableRole,
): Partial<Record<PickableRole, V>> {
  const next = { ...map };
  delete next[key];
  return next;
}

export const useSettingsStore = createPersistedStore<SettingsState>(
  "SettingsStore",
  (set) => ({
    ...DEFAULTS,

    setShowRawToolCalls: (show) => set({ showRawToolCalls: show }),
    setShowTokenUsage: (show) => set({ showTokenUsage: show }),
    setDeleteFromWdk: (v) => set({ deleteFromWdk: v }),
    setCodeExecutionEnabled: (codeExecutionEnabled) => set({ codeExecutionEnabled }),
    setPlanExecuteEnabled: (planExecuteEnabled) => set({ planExecuteEnabled }),
    setPlanExecuteProvider: (planExecuteProvider) => set({ planExecuteProvider }),
    setTextScale: (scale) => set({ textScale: clampTextScale(scale) }),
    setContentWidth: (contentWidth) => set({ contentWidth }),
    setTheme: (theme) => set({ theme }),
    setContrast: (contrast) => set({ contrast }),
    setColorPalette: (colorPalette) => set({ colorPalette }),
    dismissFirstRunHint: () => set({ firstRunHintDismissed: true }),
    setPhaseModel: (role, id) =>
      set((state) => ({
        phaseModels:
          id == null || id === ""
            ? withoutKey(state.phaseModels, role)
            : { ...state.phaseModels, [role]: id },
      })),
    setPhaseReasoning: (role, effort) =>
      set((state) => ({
        phaseReasoning:
          effort == null
            ? withoutKey(state.phaseReasoning, role)
            : { ...state.phaseReasoning, [role]: effort },
      })),
    // Both maps move in one commit: a preset is all-or-nothing, and setting
    // roles one at a time would render intermediate half-applied states. A
    // preset covers one assistant, so the roles of the others are kept.
    applyPhasePreset: (models, reasoning) =>
      set((state) => ({
        phaseModels: { ...state.phaseModels, ...models },
        phaseReasoning: { ...state.phaseReasoning, ...reasoning },
      })),
    resetToDefaults: () => set({ ...DEFAULTS, phaseModels: {}, phaseReasoning: {} }),
  }),
  {
    name: "strategist-settings",
    partialize: (s) => storedSettings.parse(s),
    merge: (stored, current) => ({
      ...current,
      ...storedSettings.optional().parse(stored),
    }),
  },
);

if (typeof document !== "undefined") {
  useSettingsStore.subscribe((s) => s.textScale, applyTextScale, {
    fireImmediately: true,
  });
  useSettingsStore.subscribe((s) => s.contentWidth, applyContentWidth, {
    fireImmediately: true,
  });
  useSettingsStore.subscribe((s) => s.theme, applyThemeMode, {
    fireImmediately: true,
  });
  useSettingsStore.subscribe((s) => s.contrast, applyContrastMode, {
    fireImmediately: true,
  });
  useSettingsStore.subscribe((s) => s.colorPalette, applyColorPalette, {
    fireImmediately: true,
  });
}

export function usesDefaultModels(
  state: Pick<SettingsState, "phaseModels" | "phaseReasoning">,
): boolean {
  return (
    Object.keys(state.phaseModels).length === 0 &&
    Object.keys(state.phaseReasoning).length === 0
  );
}

/** Clear the stored settings, sidebar and right rail under the keys they persist to. */
export function resetAllPersistedSettings(): void {
  for (const store of [useSettingsStore, useLeftSidebarStore, useRightRailStore]) {
    store.persist.clearStorage();
  }
}
