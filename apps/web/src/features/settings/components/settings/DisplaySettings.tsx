"use client";

import { useShallow } from "zustand/react/shallow";

import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { ContentWidthPicker, DisplaySizePicker } from "@/lib/components/DisplayPickers";
import { THEME_MODES, type ThemeMode } from "@/lib/displaySettings";
import { useSettingsStore } from "@/state/useSettingsStore";

import { SettingsRow, SettingsSection, SettingsSwitch } from "./SettingsRow";

const THEME_LABELS: Record<ThemeMode, string> = {
  light: "Light",
  dark: "Dark",
  system: "System",
};

export function DisplaySettings() {
  const {
    textScale,
    setTextScale,
    contentWidth,
    setContentWidth,
    theme,
    setTheme,
    contrast,
    setContrast,
    colorPalette,
    setColorPalette,
  } = useSettingsStore(
    useShallow((s) => ({
      textScale: s.textScale,
      setTextScale: s.setTextScale,
      contentWidth: s.contentWidth,
      setContentWidth: s.setContentWidth,
      theme: s.theme,
      setTheme: s.setTheme,
      contrast: s.contrast,
      setContrast: s.setContrast,
      colorPalette: s.colorPalette,
      setColorPalette: s.setColorPalette,
    })),
  );

  return (
    <div className="space-y-8">
      <SettingsSection title="Layout and scaling">
        <SettingsRow
          label="Display size"
          hint="Scales text, controls, and charts across Strategist (80% to 200%)."
        >
          <DisplaySizePicker textScale={textScale} onChange={setTextScale} />
        </SettingsRow>
        <SettingsRow
          label="Content width"
          hint="Sets how wide the conversation column expands on large screens."
        >
          <ContentWidthPicker contentWidth={contentWidth} onChange={setContentWidth} />
        </SettingsRow>
      </SettingsSection>

      <SettingsSection title="Appearance and accessibility">
        <SettingsRow label="Theme" hint="Follows your device or stays light or dark.">
          <ToggleGroup
            type="single"
            variant="outline"
            size="sm"
            aria-label="Theme"
            value={theme}
            onValueChange={(next) => {
              const picked = THEME_MODES.find((mode) => mode === next);
              if (picked !== undefined) setTheme(picked);
            }}
          >
            {THEME_MODES.map((mode) => (
              <ToggleGroupItem key={mode} value={mode} className="px-3 text-xs">
                {THEME_LABELS[mode]}
              </ToggleGroupItem>
            ))}
          </ToggleGroup>
        </SettingsRow>
        <SettingsSwitch
          testId="high-contrast-switch"
          label="High contrast"
          hint="Strengthens borders and foreground text contrast for AAA legibility."
          checked={contrast === "high"}
          onCheckedChange={(on) => setContrast(on ? "high" : "normal")}
        />
        <SettingsSwitch
          testId="colorblind-palette-switch"
          label="Color-vision-safe palette"
          hint="Uses an Okabe-Ito palette instead of red/green accents in plots and status."
          checked={colorPalette === "colorblind"}
          onCheckedChange={(on) => setColorPalette(on ? "colorblind" : "default")}
        />
      </SettingsSection>
    </div>
  );
}
