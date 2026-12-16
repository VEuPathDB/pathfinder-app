/**
 * Journey 3: the tab's export asks the chat for the step. The button sends one
 * message naming the volcano cut, opens the thread, and writes nothing itself.
 */

import type { BrowserContext } from "@playwright/test";

import { test, expect, BASE_URL } from "../fixtures/test";
import { CSRF_HEADERS } from "../fixtures/api-client";
import {
  COMPARED_ANALYSIS,
  EDA_RECORDING_MISSING,
  edaJson,
  EXPORT_STEP_MESSAGE,
  NEEDS_QA_RECORDING,
  routeEdaReads,
  SITE_ID,
} from "../fixtures/eda";
import { gotoOnSite } from "../pages/navigation";

async function openConversation(context: BrowserContext): Promise<string> {
  const response = await context.request.post(`${BASE_URL}/api/v1/conversations/open`, {
    data: { siteId: SITE_ID },
    headers: CSRF_HEADERS,
  });
  if (!response.ok()) throw new Error(`open failed: ${response.status()}`);
  const body = (await response.json()) as { conversationId?: string; id?: string };
  const id = body.conversationId ?? body.id;
  if (id === undefined || id === "") throw new Error("open returned no id");
  return id;
}

test.describe("EDA export as a strategy step", () => {
  test.skip(EDA_RECORDING_MISSING, NEEDS_QA_RECORDING);
  test("the figure of a compute asks the chat for the step", async ({
    page,
    context,
    chatPage,
  }) => {
    const conversationId = await openConversation(context);
    await routeEdaReads(page);

    const writes: string[] = [];
    await page.route(`**/api/v1/conversations/${conversationId}/eda`, async (route) => {
      if (route.request().method() === "GET") {
        await route.fulfill(edaJson({ analysis: COMPARED_ANALYSIS }));
        return;
      }
      writes.push(route.request().method());
      await route.abort();
    });

    await gotoOnSite(page, SITE_ID, `conversation/${conversationId}/study`);
    await expect(page.getByTestId("eda-viz-volcano")).toBeVisible({ timeout: 60_000 });

    const exportButton = page.getByRole("button", { name: "Export as step" });
    await expect(exportButton).toBeEnabled({ timeout: 20_000 });
    await exportButton.click();

    await expect(page).toHaveURL(
      new RegExp(`/strategist/conversation/${conversationId}$`),
    );
    await expect(chatPage.userMessage(EXPORT_STEP_MESSAGE)).toBeVisible({
      timeout: 60_000,
    });
    expect(writes).toEqual([]);
  });
});
