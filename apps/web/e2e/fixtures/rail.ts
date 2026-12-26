import type { Page } from "@playwright/test";

/** Open the rail's Notes panel and unfold the assistant's notes. */
export async function openNotes(page: Page): Promise<void> {
  const notes = page.getByRole("button", { name: "Open Notes", exact: true });
  if ((await notes.count()) > 0) await notes.click();
  const fold = page
    .getByRole("region", { name: "Notes detail", exact: true })
    .getByRole("button", { name: /^Assistant's notes/ });
  if ((await fold.getAttribute("aria-expanded")) !== "true") await fold.click();
}
