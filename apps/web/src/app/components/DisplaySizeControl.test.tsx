/**
 * @vitest-environment jsdom
 */
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { TooltipProvider } from "@/components/ui/tooltip";
import { useSettingsStore } from "@/state/useSettingsStore";

import { DisplaySizeControl } from "./DisplaySizeControl";

describe("DisplaySizeControl", () => {
  beforeEach(() => {
    useSettingsStore.setState({ textScale: 100 });
  });

  afterEach(() => {
    cleanup();
    document.documentElement.style.fontSize = "";
  });

  it("opens the Display size menu and updates the active percentage", async () => {
    render(
      <TooltipProvider>
        <DisplaySizeControl />
      </TooltipProvider>,
    );

    const trigger = screen.getByRole("button", { name: "Display size" });
    await userEvent.click(trigger);

    const menu = await screen.findByRole("menu");
    expect(menu).toHaveTextContent("Display size");
    expect(menu).toHaveTextContent("100%");

    await userEvent.click(screen.getByRole("radio", { name: "115%" }));

    expect(useSettingsStore.getState().textScale).toBe(115);
    expect(document.documentElement.style.fontSize).toBe("115%");
    expect(menu).toHaveTextContent("115%");
  });
});
