/**
 * @vitest-environment jsdom
 */
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it } from "vitest";
import type { SiteResponse } from "@strategist/shared/generated/types/SiteResponse";

import { createTestWrapper } from "@/lib/query/testing";

import { server } from "../../../../vitest.msw-setup";
import { GenomeViewTab } from "./GenomeViewTab";

const TOXODB: SiteResponse = {
  id: "toxodb",
  name: "ToxoDB",
  displayName: "ToxoDB",
  baseUrl: "https://qa.toxodb.org/toxo.qa/service",
  projectId: "ToxoDB",
  isPortal: false,
  siteOrigin: "https://qa.toxodb.org",
  signInUrl: "https://qa.toxodb.org/toxo.qa/app/user/login",
  pageUrl: "https://qa.toxodb.org/toxo.qa/app/strategist",
  available: true,
  unavailableReason: null,
  offersAudits: false,
};

describe("GenomeViewTab", () => {
  afterEach(cleanup);

  it("renders chromosome locus tracks and updates selected gene details", async () => {
    server.use(
      http.get("http://localhost:3000/strategist/api/v1/sites", () =>
        HttpResponse.json([TOXODB]),
      ),
      http.get(
        "http://localhost:3000/strategist/api/v1/conversations/conv-1/genome-view",
        () =>
          HttpResponse.json({
            wdkStepId: 99,
            stepName: "Oocyst genes",
            recordClass: "transcript",
            siteId: "toxodb",
            supported: true,
            unsupportedReason: null,
            totalRecords: 1,
            sampledRecords: 1,
            mappedLoci: 1,
            truncated: false,
            wdkUrl: null,
            chromosomes: [
              {
                chromosome: "TGME49_chrVIII",
                organism: "Toxoplasma gondii ME49",
                maxEnd: 500000,
                loci: [
                  {
                    id: "TGME49_217490",
                    url: "https://qa.toxodb.org/toxo.qa/app/record/gene/TGME49_217490",
                    geneName: "LCCL",
                    product: "LCCL domain protein",
                    organism: "Toxoplasma gondii ME49",
                    chromosome: "TGME49_chrVIII",
                    start: 100000,
                    end: 105000,
                    strand: "+",
                  },
                ],
              },
            ],
          }),
      ),
    );
    const { Wrapper } = createTestWrapper();
    render(<GenomeViewTab conversationId="conv-1" siteId="toxodb" stepId={99} />, {
      wrapper: Wrapper,
    });

    expect(await screen.findByTestId("genome-chr-TGME49_chrVIII")).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "LCCL" }));
    expect(screen.getByTestId("genome-locus-detail")).toHaveTextContent(
      "LCCL domain protein",
    );
    expect(screen.getByRole("link", { name: "TGME49_217490" })).toHaveAttribute(
      "href",
      "https://qa.toxodb.org/toxo.qa/app/record/gene/TGME49_217490",
    );
  });

  it("shows a fallback state when coordinates are unsupported", async () => {
    server.use(
      http.get(
        "http://localhost:3000/strategist/api/v1/conversations/conv-1/genome-view",
        () =>
          HttpResponse.json({
            wdkStepId: 12,
            stepName: "Datasets",
            recordClass: "dataset",
            siteId: "toxodb",
            supported: false,
            unsupportedReason: "No genomic coordinates available.",
            totalRecords: 3,
            sampledRecords: 0,
            mappedLoci: 0,
            truncated: false,
            wdkUrl: null,
            chromosomes: [],
          }),
      ),
    );
    const { Wrapper } = createTestWrapper();
    render(<GenomeViewTab conversationId="conv-1" siteId="toxodb" stepId={12} />, {
      wrapper: Wrapper,
    });

    expect(await screen.findByTestId("genome-view-unsupported")).toHaveTextContent(
      "No genomic coordinates available.",
    );
  });
});
