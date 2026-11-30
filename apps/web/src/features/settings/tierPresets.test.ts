import { describe, expect, it } from "vitest";
import type { TierPreset } from "@strategist/shared/generated/types/TierPreset";
import {
  applyTierPreset,
  deriveActiveTier,
  distinctPresets,
  presetOnSwitch,
  presetsForProvider,
  rolesForAssistant,
  CUSTOM_TIER,
} from "@/features/settings/tierPresets";
import { picksFilledFromTier } from "@/lib/models/tierFill";
import {
  ANTHROPIC_SMALL,
  OPENAI_STANDARD,
  OPENAI_FLAGSHIP,
  OPENAI_SMALL,
} from "@/lib/models/__fixtures__/models";

const cfg = (modelId: string, reasoningEffort: "low" | "medium" | "high") => ({
  modelId,
  reasoningEffort,
});

const strategist = (
  thinker: ReturnType<typeof cfg>,
  worker: ReturnType<typeof cfg>,
): TierPreset => ({
  roles: {
    lead: thinker,
    frame: thinker,
    execution: worker,
    verification: worker,
    explore: thinker,
  },
});

const STANDARD = cfg(OPENAI_STANDARD.id, "medium");
const SMALL = cfg(OPENAI_SMALL.id, "medium");
const SMALL_LOW = cfg(OPENAI_SMALL.id, "low");
const FLAGSHIP = cfg(OPENAI_FLAGSHIP.id, "high");

const DEFAULT_TIER = strategist(STANDARD, SMALL);
const QUALITY_TIER = strategist(FLAGSHIP, STANDARD);
const BALANCED_TIER = strategist(STANDARD, SMALL);
const FAST_TIER = strategist(SMALL_LOW, SMALL_LOW);

const PRESETS = {
  strategist: {
    openai: {
      default: DEFAULT_TIER,
      quality: QUALITY_TIER,
      balanced: BALANCED_TIER,
      fast: FAST_TIER,
    },
    anthropic: {
      default: strategist(
        cfg(ANTHROPIC_SMALL.id, "medium"),
        cfg(ANTHROPIC_SMALL.id, "medium"),
      ),
    },
  },
  helper: {
    openai: {
      default: { roles: { lead: SMALL } },
      quality: { roles: { lead: STANDARD } },
      balanced: { roles: { lead: SMALL } },
      fast: { roles: { lead: SMALL_LOW } },
    },
  },
};

describe("presetsForProvider", () => {
  it("returns the tiers of one assistant on one provider", () => {
    expect(Object.keys(presetsForProvider(PRESETS, "strategist", "openai"))).toEqual([
      "default",
      "quality",
      "balanced",
      "fast",
    ]);
  });

  it("returns empty for an unknown assistant or provider rather than throwing", () => {
    expect(presetsForProvider(PRESETS, "curator", "openai")).toEqual({});
    expect(presetsForProvider(PRESETS, "strategist", "nope")).toEqual({});
  });

  it("returns empty when presets are still loading", () => {
    expect(presetsForProvider(undefined, "strategist", "openai")).toEqual({});
  });
});

describe("rolesForAssistant", () => {
  it("names the roles of the assistant in use, and nobody else's", () => {
    expect(rolesForAssistant(PRESETS, "strategist", "openai")).toEqual([
      "lead",
      "frame",
      "verification",
      "explore",
    ]);
    expect(rolesForAssistant(PRESETS, "helper", "openai")).toEqual(["lead"]);
  });

  it("names no role while the presets are loading", () => {
    expect(rolesForAssistant(undefined, "strategist", "openai")).toEqual([]);
  });
});

describe("presetOnSwitch", () => {
  const openai = PRESETS.strategist.openai;

  it("keeps the tier the researcher is on", () => {
    expect(presetOnSwitch(openai, "quality", "default")).toBe(QUALITY_TIER);
  });

  it("takes the deployment's tier for a custom setup or a tier the provider lacks", () => {
    expect(presetOnSwitch(openai, CUSTOM_TIER, "fast")).toBe(FAST_TIER);
    expect(presetOnSwitch(PRESETS.strategist.anthropic, "quality", "default")).toBe(
      PRESETS.strategist.anthropic.default,
    );
  });

  it("takes the first tier when the deployment names none the provider has", () => {
    expect(presetOnSwitch(openai, CUSTOM_TIER, undefined)).toBe(DEFAULT_TIER);
  });

  it("finds nothing on a provider with no tiers", () => {
    expect(presetOnSwitch({}, "quality", "default")).toBe(undefined);
  });
});

describe("distinctPresets", () => {
  const openai = PRESETS.strategist.openai;

  it("keeps the deployment's tier over a later tier that runs the same models", () => {
    expect(Object.keys(distinctPresets(openai, "default"))).toEqual([
      "default",
      "quality",
      "fast",
    ]);
  });

  it("keeps the first of two equal tiers when the deployment names neither", () => {
    expect(Object.keys(distinctPresets(openai, "fast"))).toEqual([
      "fast",
      "default",
      "quality",
    ]);
    expect(Object.keys(distinctPresets(openai, undefined))).toEqual([
      "default",
      "quality",
      "fast",
    ]);
  });

  it("keeps every tier when no two are equal", () => {
    const unequal = { fast: FAST_TIER, quality: QUALITY_TIER, default: DEFAULT_TIER };
    expect(Object.keys(distinctPresets(unequal, undefined))).toEqual([
      "fast",
      "quality",
      "default",
    ]);
  });
});

describe("applyTierPreset", () => {
  it("sets the model and effort of every role the researcher picks", () => {
    expect(applyTierPreset(QUALITY_TIER)).toEqual({
      models: {
        lead: OPENAI_FLAGSHIP.id,
        frame: OPENAI_FLAGSHIP.id,
        verification: OPENAI_STANDARD.id,
        explore: OPENAI_FLAGSHIP.id,
      },
      reasoning: {
        lead: "high",
        frame: "high",
        verification: "medium",
        explore: "high",
      },
    });
  });

  it("sets the one role of a one-agent assistant", () => {
    expect(applyTierPreset(PRESETS.helper.openai.quality)).toEqual({
      models: { lead: OPENAI_STANDARD.id },
      reasoning: { lead: "medium" },
    });
  });

  it("round-trips: applying a preset makes it the active tier", () => {
    const applied = applyTierPreset(QUALITY_TIER);
    expect(
      deriveActiveTier(
        PRESETS,
        "strategist",
        "openai",
        applied.models,
        applied.reasoning,
        "default",
      ),
    ).toBe("quality");
  });
});

describe("deriveActiveTier", () => {
  it("reports the tier whose every role matches", () => {
    const applied = applyTierPreset(DEFAULT_TIER);
    expect(
      deriveActiveTier(
        PRESETS,
        "strategist",
        "openai",
        applied.models,
        applied.reasoning,
        "default",
      ),
    ).toBe("default");
  });

  it("distinguishes tiers that differ only by reasoning effort", () => {
    // The helper runs one model on default and fast; only effort separates
    // them, so a model-only comparison would conflate the two.
    const applied = applyTierPreset(PRESETS.helper.openai.fast);
    expect(
      deriveActiveTier(
        PRESETS,
        "helper",
        "openai",
        applied.models,
        applied.reasoning,
        "default",
      ),
    ).toBe("fast");
  });

  it("recognises a preset when every role the researcher picks matches it", () => {
    // The repair role differs between quality and the deployment's default,
    // and the researcher has no row to pin it on.
    const models = {
      lead: OPENAI_FLAGSHIP.id,
      frame: OPENAI_FLAGSHIP.id,
      verification: OPENAI_STANDARD.id,
      explore: OPENAI_FLAGSHIP.id,
    };
    const reasoning = {
      lead: "high" as const,
      frame: "high" as const,
      verification: "medium" as const,
      explore: "high" as const,
    };
    expect(
      deriveActiveTier(PRESETS, "strategist", "openai", models, reasoning, "default"),
    ).toBe("quality");
  });

  it("reads a tier saved before the explore pick existed as that tier", () => {
    const saved = {
      models: {
        lead: OPENAI_FLAGSHIP.id,
        frame: OPENAI_FLAGSHIP.id,
        verification: OPENAI_STANDARD.id,
      },
      reasoning: {
        lead: "high" as const,
        frame: "high" as const,
        verification: "medium" as const,
      },
    };
    const filled = picksFilledFromTier(
      Object.values(presetsForProvider(PRESETS, "strategist", "openai")),
      saved,
    );

    expect(filled.models.explore).toBe(OPENAI_FLAGSHIP.id);
    expect(
      deriveActiveTier(
        PRESETS,
        "strategist",
        "openai",
        filled.models,
        filled.reasoning,
        "default",
      ),
    ).toBe("quality");
  });

  it("is custom when a single role model is changed", () => {
    const applied = applyTierPreset(QUALITY_TIER);
    const models = { ...applied.models, verification: OPENAI_FLAGSHIP.id };
    expect(
      deriveActiveTier(
        PRESETS,
        "strategist",
        "openai",
        models,
        applied.reasoning,
        "default",
      ),
    ).toBe(CUSTOM_TIER);
  });

  it("is custom when a single role effort is changed", () => {
    const applied = applyTierPreset(QUALITY_TIER);
    const reasoning = { ...applied.reasoning, frame: "low" as const };
    expect(
      deriveActiveTier(
        PRESETS,
        "strategist",
        "openai",
        applied.models,
        reasoning,
        "default",
      ),
    ).toBe(CUSTOM_TIER);
  });

  it("reports the deployment tier when nothing is pinned", () => {
    expect(deriveActiveTier(PRESETS, "strategist", "openai", {}, {}, "balanced")).toBe(
      "balanced",
    );
    expect(deriveActiveTier(PRESETS, "strategist", "openai", {}, {}, "default")).toBe(
      "default",
    );
  });

  it("prefers the deployment tier when two presets carry the same config", () => {
    // The helper runs one config on default and balanced, so the picks alone
    // cannot separate them.
    expect(deriveActiveTier(PRESETS, "helper", "openai", {}, {}, "balanced")).toBe(
      "balanced",
    );
    expect(deriveActiveTier(PRESETS, "helper", "openai", {}, {}, "default")).toBe(
      "default",
    );
  });

  it("is custom when one pin leaves the deployment tier", () => {
    expect(
      deriveActiveTier(
        PRESETS,
        "strategist",
        "openai",
        { verification: OPENAI_FLAGSHIP.id },
        { verification: "high" },
        "balanced",
      ),
    ).toBe(CUSTOM_TIER);
  });

  it("reports the preset the pins reach, deployment tier or not", () => {
    const applied = applyTierPreset(QUALITY_TIER);
    expect(
      deriveActiveTier(
        PRESETS,
        "strategist",
        "openai",
        applied.models,
        applied.reasoning,
        "balanced",
      ),
    ).toBe("quality");
  });

  it("fills a role no pin names from the deployment tier", () => {
    // The planning roles are unpinned, so the deployment tier decides whether
    // the pinned checking role completes the quality preset.
    const models = { verification: OPENAI_STANDARD.id };
    const reasoning = { verification: "medium" as const };
    expect(
      deriveActiveTier(PRESETS, "strategist", "openai", models, reasoning, "quality"),
    ).toBe("quality");
    expect(
      deriveActiveTier(PRESETS, "strategist", "openai", models, reasoning, "default"),
    ).toBe(CUSTOM_TIER);
  });

  it("is custom when a role is missing and the deployment tier is unknown", () => {
    const applied = applyTierPreset(DEFAULT_TIER);
    const { lead: _lead, ...partial } = applied.models;
    expect(
      deriveActiveTier(
        PRESETS,
        "strategist",
        "openai",
        partial,
        applied.reasoning,
        undefined,
      ),
    ).toBe(CUSTOM_TIER);
  });

  it("does not match a tier from a different provider", () => {
    // Anthropic's default has the same SHAPE; selecting openai must not match it.
    const applied = applyTierPreset(PRESETS.strategist.anthropic.default);
    expect(
      deriveActiveTier(
        PRESETS,
        "strategist",
        "openai",
        applied.models,
        applied.reasoning,
        "default",
      ),
    ).toBe(CUSTOM_TIER);
  });

  it("is custom when presets have not loaded", () => {
    const applied = applyTierPreset(DEFAULT_TIER);
    expect(
      deriveActiveTier(
        undefined,
        "strategist",
        "openai",
        applied.models,
        applied.reasoning,
        "default",
      ),
    ).toBe(CUSTOM_TIER);
  });

  it("is custom when the deployment names a tier the presets do not carry", () => {
    expect(deriveActiveTier(PRESETS, "strategist", "openai", {}, {}, "custom")).toBe(
      CUSTOM_TIER,
    );
  });
});
