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

  it("renders native WDK genome summary sequences, opens single locus details and cluster dialogs, and toggles empty chromosomes", async () => {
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
            totalRecords: 3,
            sampledRecords: 3,
            mappedLoci: 3,
            truncated: false,
            displayLimitExceeded: false,
            maxLength: 1000000,
            wdkUrl: null,
            chromosomes: [],
            sequences: [
              {
                sourceId: "TGME49_chrVIII",
                organism: "Toxoplasma gondii ME49",
                chromosome: "VIII",
                length: 1000000,
                percentLength: 100,
                featureCount: 3,
                url: "https://qa.toxodb.org/toxo.qa/app/record/genomic-sequence/TGME49_chrVIII",
                regions: [
                  {
                    id: "r1",
                    isForward: true,
                    start: 100000,
                    end: 105000,
                    percentStart: 10,
                    percentLength: 0.5,
                    featureCount: 1,
                    features: [
                      {
                        sourceId: "TGME49_217490",
                        sequenceId: "TGME49_chrVIII",
                        description: "LCCL domain protein",
                        start: 100000,
                        end: 105000,
                        isForward: true,
                        percentStart: 10,
                        percentLength: 0.5,
                        url: "https://qa.toxodb.org/toxo.qa/app/record/gene/TGME49_217490",
                      },
                    ],
                  },
                  {
                    id: "r2",
                    isForward: false,
                    start: 400000,
                    end: 420000,
                    percentStart: 40,
                    percentLength: 2,
                    featureCount: 2,
                    features: [
                      {
                        sourceId: "TGME49_200001",
                        sequenceId: "TGME49_chrVIII",
                        description: "Hypothetical protein A",
                        start: 400000,
                        end: 405000,
                        isForward: false,
                        percentStart: 40,
                        percentLength: 0.5,
                        url: "https://qa.toxodb.org/toxo.qa/app/record/gene/TGME49_200001",
                      },
                      {
                        sourceId: "TGME49_200002",
                        sequenceId: "TGME49_chrVIII",
                        description: "Hypothetical protein B",
                        start: 412000,
                        end: 420000,
                        isForward: false,
                        percentStart: 41.2,
                        percentLength: 0.8,
                        url: "https://qa.toxodb.org/toxo.qa/app/record/gene/TGME49_200002",
                      },
                    ],
                  },
                ],
              },
              {
                sourceId: "TGME49_chrIb",
                organism: "Toxoplasma gondii ME49",
                chromosome: "Ib",
                length: 500000,
                percentLength: 50,
                featureCount: 0,
                url: null,
                regions: [],
              },
            ],
          }),
      ),
    );
    const { Wrapper } = createTestWrapper();
    render(<GenomeViewTab conversationId="conv-1" siteId="toxodb" stepId={99} />, {
      wrapper: Wrapper,
    });

    expect(await screen.findByTestId("genome-chr-VIII")).toBeVisible();
    expect(screen.queryByTestId("genome-chr-Ib")).toBeNull();

    await userEvent.click(screen.getByRole("button", { name: /TGME49_217490/ }));
    expect(screen.getByTestId("genome-locus-detail")).toHaveTextContent(
      "LCCL domain protein",
    );
    expect(screen.getByRole("link", { name: "TGME49_217490" })).toHaveAttribute(
      "href",
      "https://qa.toxodb.org/toxo.qa/app/record/gene/TGME49_217490",
    );

    await userEvent.click(
      screen.getByRole("button", { name: /2 genes in VIII:400000-420000/ }),
    );
    expect(await screen.findByText("Hypothetical protein A")).toBeVisible();
    expect(screen.getByText("Hypothetical protein B")).toBeVisible();
    await userEvent.keyboard("{Escape}");

    await userEvent.click(screen.getByLabelText("Show empty chromosomes"));
    expect(screen.getByTestId("genome-chr-Ib")).toBeVisible();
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
