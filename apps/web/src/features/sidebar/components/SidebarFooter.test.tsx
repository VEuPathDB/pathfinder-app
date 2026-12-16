/**
 * @vitest-environment jsdom
 */
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { SidebarFooter } from "./SidebarFooter";

describe("SidebarFooter", () => {
  afterEach(() => {
    cleanup();
  });

  it("renders Help immediately before Settings, plus Audits when enabled", async () => {
    const onOpenSettings = vi.fn();
    render(
      <SidebarFooter
        displayControl={<button type="button">Display size</button>}
        offersAudits
        onOpenSettings={onOpenSettings}
      />,
    );

    const help = screen.getByRole("link", { name: "Help" });
    const gear = screen.getByRole("button", { name: "Settings" });
    expect(help.nextElementSibling).toBe(gear);
    expect(screen.getByRole("link", { name: "Audits" })).toHaveAttribute(
      "href",
      "/audits",
    );

    await userEvent.click(gear);
    expect(onOpenSettings).toHaveBeenCalledTimes(1);
  });

  it("hides Audits when the site does not offer audits", () => {
    render(<SidebarFooter offersAudits={false} onOpenSettings={() => {}} />);
    expect(
      screen.getAllByRole("link").map((link) => link.getAttribute("href")),
    ).toEqual(["/help"]);
  });
});
