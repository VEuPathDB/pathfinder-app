/**
 * @vitest-environment jsdom
 */
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { useSettingsModalStore } from "@/state/useSettingsModalStore";
import { useSettingsStore } from "@/state/useSettingsStore";

import { DisplaySizeControl } from "./DisplaySizeControl";

describe("DisplaySizeControl", () => {
  beforeEach(() => {
    useSettingsStore.getState().resetToDefaults();
    useSettingsModalStore.getState().close();
  });

  afterEach(() => {
    cleanup();
    document.documentElement.style.fontSize = "";
    document.documentElement.style.removeProperty("--thread-max-width");
  });

  it("updates display size presets, custom slider, content width, and opens Display settings", async () => {
    render(<DisplaySizeControl side="bottom" align="end" />);

    await userEvent.click(screen.getByRole("button", { name: "Display size" }));

    const menu = await screen.findByRole("menu");
    expect(menu).toHaveTextContent("Display size");
    expect(menu).toHaveTextContent("100%");

    await userEvent.click(screen.getByRole("radio", { name: "150%" }));
    expect(useSettingsStore.getState().textScale).toBe(150);
    expect(document.documentElement.style.fontSize).toBe("150%");

    fireEvent.change(screen.getByRole("slider", { name: "Custom display size" }), {
      target: { value: "180" },
    });
    expect(useSettingsStore.getState().textScale).toBe(180);

    await userEvent.click(screen.getByRole("radio", { name: "Full width" }));
    expect(useSettingsStore.getState().contentWidth).toBe("full");

    await userEvent.click(screen.getByRole("button", { name: "Display settings..." }));
    expect(useSettingsModalStore.getState().isOpen).toBe(true);
    expect(useSettingsModalStore.getState().tab).toBe("display");
  });
});
