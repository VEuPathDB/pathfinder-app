// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";

import { useSettingsStore } from "@/state/useSettingsStore";
import { DisplaySettings } from "./DisplaySettings";

beforeEach(() => useSettingsStore.getState().resetToDefaults());
afterEach(() => {
  cleanup();
  document.documentElement.removeAttribute("data-theme");
  document.documentElement.removeAttribute("data-contrast");
  document.documentElement.removeAttribute("data-palette");
  document.documentElement.style.fontSize = "";
  document.documentElement.style.removeProperty("--thread-max-width");
});

describe("DisplaySettings", () => {
  it("sets preset and custom display sizes up to 200%", () => {
    render(<DisplaySettings />);

    fireEvent.click(screen.getByRole("radio", { name: "150%" }));
    expect(useSettingsStore.getState().textScale).toBe(150);
    expect(document.documentElement.style.fontSize).toBe("150%");

    fireEvent.change(screen.getByRole("slider", { name: "Custom display size" }), {
      target: { value: "185" },
    });
    expect(useSettingsStore.getState().textScale).toBe(185);
    expect(document.documentElement.style.fontSize).toBe("185%");
  });

  it("changes content width from Wide to Full width", () => {
    render(<DisplaySettings />);

    expect(screen.getByRole("radio", { name: "Wide" })).toHaveAttribute(
      "data-state",
      "on",
    );
    fireEvent.click(screen.getByRole("radio", { name: "Full width" }));
    expect(useSettingsStore.getState().contentWidth).toBe("full");
    expect(document.documentElement.style.getPropertyValue("--thread-max-width")).toBe(
      "100%",
    );
  });

  it("switches theme, high contrast, and color-vision-safe palette", () => {
    render(<DisplaySettings />);

    fireEvent.click(screen.getByRole("radio", { name: "Dark" }));
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");

    fireEvent.click(screen.getByRole("switch", { name: "High contrast" }));
    expect(document.documentElement.getAttribute("data-contrast")).toBe("high");

    fireEvent.click(screen.getByRole("switch", { name: "Color-vision-safe palette" }));
    expect(document.documentElement.getAttribute("data-palette")).toBe("colorblind");
  });
});
