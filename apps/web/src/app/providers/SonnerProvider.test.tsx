/**
 * @vitest-environment jsdom
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, render } from "@testing-library/react";

const { toasterProps } = vi.hoisted(() => ({
  toasterProps: [] as Array<Record<string, unknown>>,
}));

vi.mock("sonner", () => ({
  Toaster: (props: Record<string, unknown>) => {
    toasterProps.push(props);
    return null;
  },
}));

import { SonnerProvider } from "./SonnerProvider";

describe("SonnerProvider", () => {
  afterEach(() => {
    cleanup();
    toasterProps.length = 0;
    document.documentElement.removeAttribute("data-theme");
  });

  it("tracks the root data-theme attribute so toasts match light and dark mode", async () => {
    render(<SonnerProvider />);
    expect(toasterProps.at(-1)?.["theme"]).toBe("light");

    await act(async () => {
      document.documentElement.setAttribute("data-theme", "dark");
      await new Promise((resolve) => setTimeout(resolve, 0));
    });
    expect(toasterProps.at(-1)?.["theme"]).toBe("dark");
  });
});
