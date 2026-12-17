import { describe, expect, it } from "vitest";
import type { ModelCatalogEntry } from "@strategist/shared";

import {
  INLINE_DATA_FILE_MAX_BYTES,
  MAX_ATTACHMENT_BYTES,
  acceptFor,
  attachHint,
  attachLabel,
  attachmentKind,
  fileRefusal,
  geminiLargeFileWarning,
  messageRefusal,
  readerModel,
  notAcceptedSentence,
  readsLabel,
} from "./attachments";
import {
  ANTHROPIC_SMALL,
  DEFAULT_MODEL,
  GOOGLE_STANDARD,
} from "@/lib/models/__fixtures__/models";

function model(id: string, name: string, reads: boolean): ModelCatalogEntry {
  const [provider = "", modelName = ""] = id.split(":");
  return {
    id,
    name,
    modelName,
    rank: "standard",
    provider: provider as ModelCatalogEntry["provider"],
    enabled: true,
    supportsImages: reads,
    supportsDocuments: reads,
  };
}

const READER = model(DEFAULT_MODEL.id, DEFAULT_MODEL.name, true);
const FLASH = model(GOOGLE_STANDARD.id, GOOGLE_STANDARD.name, true);
const BLIND = model(ANTHROPIC_SMALL.id, ANTHROPIC_SMALL.name, false);
const CATALOG = [READER, FLASH, BLIND];
const MIB = 1024 * 1024;

function file(
  name: string,
  type: string,
  size = 100,
): { name: string; type: string; size: number } {
  return { name, type, size };
}

describe("attachmentKind", () => {
  it.each([
    ["ids.csv", "text/csv", "gene-ids"],
    ["ids.tsv", "", "gene-ids"],
    ["ids.txt", "text/plain", "gene-ids"],
    ["metrics.json", "application/json", "data-file"],
    ["table.png", "image/png", "image"],
    ["photo.jpeg", "image/jpeg", "image"],
    ["scan.webp", "image/webp", "image"],
    ["anim.gif", "image/gif", "image"],
    ["paper.pdf", "application/pdf", "pdf"],
    ["page.html", "text/html", null],
    ["vector.svg", "image/svg+xml", null],
  ])("%s (%s) is %s", (name, type, kind) => {
    expect(attachmentKind(file(name, type))).toBe(kind);
  });
});

describe("acceptFor", () => {
  it("offers images and PDFs only to a model that reads them", () => {
    expect(acceptFor(READER)).toBe(
      ".csv,.tsv,.txt,.json,text/csv,text/tab-separated-values,text/plain,application/json," +
        "image/png,image/jpeg,image/webp,image/gif,application/pdf",
    );
    expect(acceptFor(BLIND)).toBe(
      ".csv,.tsv,.txt,.json,text/csv,text/tab-separated-values,text/plain,application/json",
    );
    expect(acceptFor(BLIND, false)).toBe(
      ".csv,.tsv,.txt,text/csv,text/tab-separated-values,text/plain",
    );
  });
});

describe("geminiLargeFileWarning", () => {
  it("warns non-blockingly when a large tabular file is paired with Google", () => {
    const bigCsv = file("counts.csv", "text/csv", INLINE_DATA_FILE_MAX_BYTES + 1);
    const smallCsv = file("small.csv", "text/csv", 1024);

    expect(geminiLargeFileWarning([bigCsv], "google", true)).toContain(
      "counts.csv is over 100 KB.",
    );
    expect(geminiLargeFileWarning([bigCsv], "openai", true)).toBe(null);
    expect(geminiLargeFileWarning([smallCsv], "google", true)).toBe(null);
    expect(geminiLargeFileWarning([bigCsv], "google", false)).toBe(null);
  });
});

describe("fileRefusal", () => {
  it("accepts a file at the per-file cap", () => {
    expect(fileRefusal(file("ids.csv", "text/csv", MAX_ATTACHMENT_BYTES))).toBe(null);
  });

  it("refuses a file over the per-file cap", () => {
    expect(
      fileRefusal(file("big.png", "image/png", MAX_ATTACHMENT_BYTES + 2 * MIB)),
    ).toBe("big.png is 12.0 MB; one attachment can be at most 10 MB.");
  });
});

describe("messageRefusal", () => {
  it("accepts six files within 20 MB", () => {
    expect(messageRefusal(Array.from({ length: 6 }, () => 3 * MIB))).toBe(null);
  });

  it("refuses a seventh file", () => {
    expect(messageRefusal(Array.from({ length: 7 }, () => 10))).toBe(
      "One message can carry at most 6 attachments; this one has 7.",
    );
  });

  it("refuses a message over 20 MB", () => {
    expect(messageRefusal([8 * MIB, 8 * MIB, 8 * MIB])).toBe(
      "These attachments come to 24.0 MB; one message can carry at most 20 MB.",
    );
  });
});

describe("readerModel", () => {
  const defaults = { explore: BLIND.id, lead: READER.id, helper: FLASH.id };

  it("reads the explore role's model for a Strategist thread", () => {
    expect(readerModel("strategist", {}, defaults, CATALOG)).toBe(BLIND);
    expect(readerModel("strategist", { explore: READER.id }, defaults, CATALOG)).toBe(
      READER,
    );
  });

  it("reads the role named after a one-agent assistant for its thread", () => {
    expect(readerModel("helper", {}, defaults, CATALOG)).toBe(FLASH);
  });

  it("reads the auditor's model for an audit thread", () => {
    expect(readerModel("audit", {}, { auditor: READER.id }, CATALOG)?.id).toBe(
      READER.id,
    );
  });

  it("is unknown while the catalog has not loaded", () => {
    expect(readerModel("strategist", {}, defaults, [])).toBe(undefined);
  });
});

describe("attachLabel and attachHint", () => {
  it("name what the reader takes", () => {
    expect(attachLabel(READER)).toBe("Attach a gene-ID list, an image or a PDF");
    expect(attachHint(READER)).toBe(null);
  });

  it("say why a reader that reads no file is offered gene-ID lists alone", () => {
    expect(attachLabel(BLIND)).toBe("Attach a gene-ID list");
    expect(attachHint(BLIND)).toBe(
      `${ANTHROPIC_SMALL.name} does not read images or PDFs; choose a model that does in Settings.`,
    );
  });
});

describe("readsLabel", () => {
  it("names the kinds a model reads", () => {
    expect(readsLabel(READER)).toBe("reads images and PDFs");
    expect(readsLabel({ ...READER, supportsDocuments: false })).toBe("reads images");
    expect(readsLabel(BLIND)).toBe(null);
  });
});

describe("notAcceptedSentence", () => {
  it("says why a reader takes no image, else which kinds are read", () => {
    expect(notAcceptedSentence(BLIND)).toBe(
      `${ANTHROPIC_SMALL.name} does not read images or PDFs; choose a model that does in Settings.`,
    );
    expect(notAcceptedSentence(READER)).toBe(
      "Strategist reads gene-ID lists and data files (.csv, .tsv, .txt, .json), images (PNG, JPEG, WebP, GIF) and PDFs.",
    );
  });
});
