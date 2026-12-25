/**
 * @vitest-environment jsdom
 */
import { describe, it, expect, beforeEach, afterEach } from "vitest";
import {
  resetAllPersistedSettings,
  usesDefaultModels,
  useSettingsStore,
} from "./useSettingsStore";
import {
  ANTHROPIC_SMALL,
  OPENAI_FLAGSHIP,
  OPENAI_SMALL,
} from "@/lib/models/__fixtures__/models";

beforeEach(() => {
  useSettingsStore.getState().resetToDefaults();
});

afterEach(() => {
  document.documentElement.removeAttribute("data-theme");
  document.documentElement.removeAttribute("data-contrast");
  document.documentElement.removeAttribute("data-palette");
  document.documentElement.style.fontSize = "";
  document.documentElement.style.removeProperty("--thread-max-width");
});

describe("state/useSettingsStore", () => {
  it("has correct defaults", () => {
    const s = useSettingsStore.getState();
    expect(s.showRawToolCalls).toBe(false);
    expect(s.showTokenUsage).toBe(false);
    expect(s.deleteFromWdk).toBe(false);
    expect(s.codeExecutionEnabled).toBe(true);
    expect(s.phaseModels).toEqual({});
    expect(s.phaseReasoning).toEqual({});
    expect(s.textScale).toBe(100);
    expect(s.contentWidth).toBe("wide");
    expect(s.theme).toBe("light");
    expect(s.contrast).toBe("normal");
    expect(s.colorPalette).toBe("default");
  });

  it("supports custom display scales between 80% and 200%", () => {
    useSettingsStore.getState().setTextScale(175);
    expect(useSettingsStore.getState().textScale).toBe(175);
    expect(document.documentElement.style.fontSize).toBe("175%");
    useSettingsStore.getState().setTextScale(300);
    expect(useSettingsStore.getState().textScale).toBe(200);
    useSettingsStore.getState().setTextScale(50);
    expect(useSettingsStore.getState().textScale).toBe(80);
  });

  it("applies content width, theme, high contrast, and color-vision-safe palette", () => {
    useSettingsStore.getState().setContentWidth("full");
    expect(document.documentElement.style.getPropertyValue("--thread-max-width")).toBe(
      "100%",
    );
    useSettingsStore.getState().setTheme("dark");
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
    useSettingsStore.getState().setContrast("high");
    expect(document.documentElement.getAttribute("data-contrast")).toBe("high");
    useSettingsStore.getState().setColorPalette("colorblind");
    expect(document.documentElement.getAttribute("data-palette")).toBe("colorblind");
  });

  it("setTextScale writes the root font size and persists it", () => {
    useSettingsStore.getState().setTextScale(130);

    expect(document.documentElement.style.fontSize).toBe("130%");
    expect(
      JSON.parse(window.localStorage.getItem("strategist-settings-20260625") ?? "{}"),
    ).toMatchObject({ state: { textScale: 130 } });
  });

  it("reads back a stored text size and applies it to the root", async () => {
    window.localStorage.setItem(
      "strategist-settings-20260625",
      JSON.stringify({ state: { textScale: 115 }, version: 0 }),
    );

    await useSettingsStore.persist.rehydrate();

    expect(useSettingsStore.getState().textScale).toBe(115);
    expect(document.documentElement.style.fontSize).toBe("115%");
  });

  it("reads back the default text size for a stored size it does not offer", async () => {
    useSettingsStore.getState().setTextScale(90);
    window.localStorage.setItem(
      "strategist-settings-20260625",
      JSON.stringify({ state: { textScale: 250 }, version: 0 }),
    );

    await useSettingsStore.persist.rehydrate();

    expect(useSettingsStore.getState().textScale).toBe(100);
    expect(document.documentElement.style.fontSize).toBe("100%");
  });

  it("resetToDefaults restores the default text size", () => {
    useSettingsStore.getState().setTextScale(90);
    useSettingsStore.getState().resetToDefaults();

    expect(useSettingsStore.getState().textScale).toBe(100);
    expect(document.documentElement.style.fontSize).toBe("100%");
  });

  it("setShowRawToolCalls updates state", () => {
    useSettingsStore.getState().setShowRawToolCalls(true);
    expect(useSettingsStore.getState().showRawToolCalls).toBe(true);
  });

  it("setShowTokenUsage updates state", () => {
    useSettingsStore.getState().setShowTokenUsage(true);
    expect(useSettingsStore.getState().showTokenUsage).toBe(true);
  });

  it("setDeleteFromWdk updates state", () => {
    useSettingsStore.getState().setDeleteFromWdk(true);
    expect(useSettingsStore.getState().deleteFromWdk).toBe(true);
  });

  it("setPhaseModel sets and clears per-phase model id", () => {
    useSettingsStore.getState().setPhaseModel("explore", OPENAI_FLAGSHIP.id);
    expect(useSettingsStore.getState().phaseModels).toEqual({
      explore: OPENAI_FLAGSHIP.id,
    });
    useSettingsStore.getState().setPhaseModel("explore", ANTHROPIC_SMALL.id);
    expect(useSettingsStore.getState().phaseModels).toEqual({
      explore: ANTHROPIC_SMALL.id,
    });
    useSettingsStore.getState().setPhaseModel("explore", null);
    expect(useSettingsStore.getState().phaseModels).toEqual({});
  });

  it("setPhaseReasoning sets and clears per-phase reasoning effort", () => {
    useSettingsStore.getState().setPhaseReasoning("explore", "high");
    expect(useSettingsStore.getState().phaseReasoning).toEqual({ explore: "high" });
    useSettingsStore.getState().setPhaseReasoning("explore", null);
    expect(useSettingsStore.getState().phaseReasoning).toEqual({});
  });

  it("resetToDefaults clears every map", () => {
    const store = useSettingsStore;
    store.getState().setShowRawToolCalls(true);
    store.getState().setPhaseModel("explore", OPENAI_SMALL.id);
    store.getState().setPhaseReasoning("explore", "low");
    store.getState().resetToDefaults();
    const s = store.getState();
    expect(s.showRawToolCalls).toBe(false);
    expect(s.phaseModels).toEqual({});
    expect(s.phaseReasoning).toEqual({});
  });

  it("reads back no stored pick for a role the researcher cannot pick", async () => {
    window.localStorage.setItem(
      "strategist-settings-20260625",
      JSON.stringify({
        state: {
          showRawToolCalls: true,
          showTokenUsage: true,
          deleteFromWdk: false,
          firstRunHintDismissed: true,
          phaseModels: {
            explore: OPENAI_FLAGSHIP.id,
            lead: ANTHROPIC_SMALL.id,
            site_help: ANTHROPIC_SMALL.id,
          },
          phaseReasoning: { explore: "high", lead: "low", site_help: "low" },
        },
        version: 0,
      }),
    );

    await useSettingsStore.persist.rehydrate();

    const s = useSettingsStore.getState();
    expect(s.phaseModels).toEqual({ explore: OPENAI_FLAGSHIP.id });
    expect(s.phaseReasoning).toEqual({ explore: "high" });
    expect(s.showRawToolCalls).toBe(true);
    expect(s.firstRunHintDismissed).toBe(true);
  });

  it("ignores corrupt persisted settings instead of throwing", async () => {
    window.localStorage.setItem(
      "strategist-settings-20260625",
      JSON.stringify({
        state: {
          showRawToolCalls: "not-a-boolean",
          phaseModels: 42,
        },
        version: 0,
      }),
    );

    await expect(useSettingsStore.persist.rehydrate()).resolves.toBeUndefined();
    expect(useSettingsStore.getState().showRawToolCalls).toBe(false);
    expect(useSettingsStore.getState().phaseModels).toEqual({});
  });

  it("resetAllPersistedSettings removes the stored model picks", () => {
    useSettingsStore.getState().setPhaseModel("explore", OPENAI_FLAGSHIP.id);
    expect(window.localStorage.getItem("strategist-settings-20260625")).toContain(
      OPENAI_FLAGSHIP.id,
    );

    resetAllPersistedSettings();

    expect(
      Object.keys(window.localStorage).filter((key) => key.startsWith("strategist-")),
    ).toEqual([]);
  });
});

describe("usesDefaultModels", () => {
  it("holds for the default settings", () => {
    expect(usesDefaultModels(useSettingsStore.getState())).toBe(true);
  });

  it("fails once a role has a model of its own", () => {
    useSettingsStore.getState().setPhaseModel("explore", OPENAI_SMALL.id);
    expect(usesDefaultModels(useSettingsStore.getState())).toBe(false);
  });

  it("fails once a role has an effort of its own", () => {
    useSettingsStore.getState().setPhaseReasoning("explore", "high");
    expect(usesDefaultModels(useSettingsStore.getState())).toBe(false);
  });

  it("fails once a tier preset is applied", () => {
    useSettingsStore
      .getState()
      .applyPhasePreset({ explore: OPENAI_FLAGSHIP.id }, { explore: "medium" });
    expect(usesDefaultModels(useSettingsStore.getState())).toBe(false);
  });

  it("holds again after the settings are reset", () => {
    useSettingsStore.getState().setPhaseModel("explore", OPENAI_SMALL.id);
    useSettingsStore.getState().resetToDefaults();
    expect(usesDefaultModels(useSettingsStore.getState())).toBe(true);
  });

  it("ignores settings that choose no model", () => {
    useSettingsStore.getState().setShowTokenUsage(false);
    useSettingsStore.getState().dismissFirstRunHint();
    expect(usesDefaultModels(useSettingsStore.getState())).toBe(true);
  });
});
