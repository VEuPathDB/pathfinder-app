/**
 * Helpers shared by composer and attachment specs: reader model selection,
 * file-chooser attachments, direct attachment posts, and exact toast queries.
 */

import { type Locator, type Page, expect } from "@playwright/test";

import type { ApiClient } from "./api-client";
import type { SettingsPage } from "../pages/settings.page";

/** The toast that reads exactly `text`. */
export function toast(page: Page, text: string | RegExp): Locator {
  return page.getByText(text, { exact: true });
}

/** Put `modelName` on the explore role that reads the user's message. */
export async function readerIs(
  page: Page,
  settingsPage: SettingsPage,
  modelName: string,
) {
  await settingsPage.open();
  await settingsPage.openTab("Model");
  const picker = page
    .getByTestId("phase-row-explore")
    .getByRole("button", { name: /^Select model:/ });
  await picker.click();
  await page
    .getByRole("row")
    .filter({ hasText: modelName })
    .getByRole("button", { name: "Select" })
    .click();
  await expect(picker).toHaveAccessibleName(`Select model: ${modelName}`);
  await settingsPage.close();
}

export interface UploadFile {
  name: string;
  mimeType: string;
  buffer: Buffer;
}

/** Attach `files` through the composer's chooser; returns the accept list it offered. */
export async function attach(page: Page, files: UploadFile[]): Promise<string> {
  const chooserPromise = page.waitForEvent("filechooser");
  await page.getByTestId("add-attachment").click();
  const chooser = await chooserPromise;
  const accept = (await chooser.element().getAttribute("accept")) ?? "";
  await chooser.setFiles(files);
  return accept;
}

/** Post one user message carrying `file` to the chat api, past the composer. */
export async function postAttachment(
  api: ApiClient,
  siteId: string,
  reader: string,
  file: UploadFile,
) {
  return api.post("api/v1/chat", {
    data: {
      conversationId: crypto.randomUUID(),
      siteId,
      phaseModels: { explore: reader },
      messages: [
        {
          id: crypto.randomUUID(),
          role: "user",
          parts: [
            { type: "text", text: "which genes are in this file?" },
            {
              type: "file",
              mediaType: file.mimeType,
              filename: file.name,
              url: `data:${file.mimeType};base64,${file.buffer.toString("base64")}`,
            },
          ],
        },
      ],
    },
  });
}
