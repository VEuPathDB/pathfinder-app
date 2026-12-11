import type { Page } from "@playwright/test";

/** Open the rail's Strategy panel and unfold the assistant's notes. */
export async function openNotes(page: Page): Promise<void> {
  const strategy = page.getByRole("button", { name: "Open Strategy", exact: true });
  if ((await strategy.count()) > 0) await strategy.click();
  const fold = page
    .getByRole("region", { name: "Strategy detail", exact: true })
    .getByRole("button", { name: /^Assistant's notes/ });
  if ((await fold.getAttribute("aria-expanded")) !== "true") await fold.click();
}
