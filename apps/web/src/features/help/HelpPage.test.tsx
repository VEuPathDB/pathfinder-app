/**
 * @vitest-environment jsdom
 */
import { afterEach, describe, expect, it } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { useSettingsModalStore } from "@/state/useSettingsModalStore";

import { HelpPage } from "./HelpPage";

afterEach(() => {
  cleanup();
  useSettingsModalStore.setState({ isOpen: false, tab: "model" });
});

const HEADINGS = [
  "What Strategist does",
  "Signing in and your site",
  "Working with a strategy",
  "What to check",
  "Memory",
  "Models, credits, and API keys",
  "When a model declines",
  "Saving, sharing, and exporting",
  "Your data",
];

function section(container: HTMLElement, id: string): HTMLElement {
  const found = container.querySelector<HTMLElement>(`section#${id}`);
  if (found === null) throw new Error(`no section ${id}`);
  return found;
}

describe("HelpPage", () => {
  it("shows its title and every section heading, in order", () => {
    render(<HelpPage siteId="plasmodb" />);

    expect(screen.getByRole("heading", { level: 1, name: "Help" })).toBeVisible();
    expect(
      screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent),
    ).toEqual(HEADINGS);
  });

  it("names what Strategist can do beyond building a strategy", () => {
    const { container } = render(<HelpPage siteId="plasmodb" />);

    expect(
      [...section(container, "what").querySelectorAll("li")].map(
        (item) => item.textContent.split(":")[0],
      ),
    ).toEqual([
      "Compare searches with known genes",
      "Evaluate and refine strategies",
      "Explore published studies",
      "Run statistical analysis and plots",
      "Search scientific literature",
    ]);
  });

  it("names the site it works on, and no site switch", () => {
    const { container } = render(<HelpPage siteId="plasmodb" />);

    expect(section(container, "sign-in")).toHaveTextContent(
      "Here, Strategist works on PlasmoDB.",
    );
    expect(container).not.toHaveTextContent("Switch site");
  });

  it("names no site before the site is known", () => {
    const { container } = render(<HelpPage siteId={null} />);

    expect(section(container, "sign-in")).toHaveTextContent(
      "Each conversation stays tied to the VEuPathDB site where you started it",
    );
    expect(container).not.toHaveTextContent("Here, Strategist works on");
  });

  it("describes tabs, drawer, vertical switch, and confirmations", () => {
    const { container } = render(<HelpPage siteId="plasmodb" />);

    const conversation = section(container, "conversation");
    expect(conversation).toHaveTextContent("Genome view");
    expect(conversation).toHaveTextContent("Vertical view");
    expect(conversation).toHaveTextContent("confirmation first");
  });

  it("links to the data statement from its own section", () => {
    render(<HelpPage siteId="plasmodb" />);

    expect(
      screen.getByRole("link", { name: "Your data in Strategist" }),
    ).toHaveAttribute("href", "/help/your-data");
  });

  it("links a declined request to the section that explains it", () => {
    render(<HelpPage siteId="plasmodb" />);

    expect(
      screen.getByRole("link", { name: "what Strategist does when a model declines" }),
    ).toHaveAttribute("href", "/help/your-data#declined");
  });

  it("leads back to the app", () => {
    render(<HelpPage siteId="plasmodb" />);

    expect(screen.getByRole("link", { name: "Back to Strategist" })).toHaveAttribute(
      "href",
      "/",
    );
  });

  it.each([
    ["Memory", "memory"],
    ["Model", "model"],
    ["Provider keys", "keys"],
  ] as const)("opens Settings on the %s tab from its mention", async (name, tab) => {
    useSettingsModalStore.setState({ isOpen: false, tab: "advanced" });
    render(<HelpPage siteId="plasmodb" />);

    const link = screen.getByRole("link", { name });
    expect(link).toHaveAttribute("href", "/conversation");
    await userEvent.click(link);

    expect(useSettingsModalStore.getState()).toMatchObject({ isOpen: true, tab });
  });

  it("names Settings as the way to pick a model and add own keys", () => {
    const { container } = render(<HelpPage siteId="plasmodb" />);

    expect(section(container, "models")).toHaveTextContent("Bring your own key");
    expect(section(container, "models")).toHaveTextContent("1,000 credits = $20");
  });
});
