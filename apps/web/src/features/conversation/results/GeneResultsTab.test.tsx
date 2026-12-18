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
import { GeneResultsTab } from "./GeneResultsTab";

const PLASMO: SiteResponse = {
  id: "plasmodb",
  name: "PlasmoDB",
  displayName: "PlasmoDB",
  baseUrl: "https://qa.plasmodb.org/plasmo.qa/service",
  projectId: "PlasmoDB",
  isPortal: false,
  siteOrigin: "https://qa.plasmodb.org",
  signInUrl: "https://qa.plasmodb.org/plasmo.qa/app/user/login",
  pageUrl: "https://qa.plasmodb.org/plasmo.qa/app/strategist",
  available: true,
  unavailableReason: null,
  offersAudits: false,
};

describe("GeneResultsTab", () => {
  afterEach(cleanup);

  it("renders a sortable paginated table with gene links and CSV export", async () => {
    const requestedUrls: string[] = [];
    server.use(
      http.get("http://localhost:3000/strategist/api/v1/sites", () =>
        HttpResponse.json([PLASMO]),
      ),
      http.get(
        "http://localhost:3000/strategist/api/v1/conversations/conv-1/step-results",
        ({ request }) => {
          requestedUrls.push(request.url);
          return HttpResponse.json({
            wdkStepId: 42,
            stepName: "Secreted kinases",
            recordClass: "transcript",
            siteId: "plasmodb",
            total: 2,
            offset: 0,
            limit: 50,
            sortBy: null,
            sortDir: null,
            columns: [
              { name: "source_id", displayName: "Gene ID", isSortable: true },
              { name: "gene_product", displayName: "Product", isSortable: true },
            ],
            rows: [
              {
                id: "PF3D7_0100100",
                url: "https://qa.plasmodb.org/plasmo.qa/app/record/gene/PF3D7_0100100",
                cells: {
                  source_id: "PF3D7_0100100",
                  gene_product: "serine/threonine protein kinase",
                },
              },
              {
                id: "PF3D7_0200200",
                url: "https://qa.plasmodb.org/plasmo.qa/app/record/gene/PF3D7_0200200",
                cells: {
                  source_id: "PF3D7_0200200",
                  gene_product: "exported kinase",
                },
              },
            ],
            exportCsvUrl:
              "/strategist/api/v1/exports/conversations/conv-1/result?format=csv&step=42",
            wdkUrl:
              "https://qa.plasmodb.org/plasmo.qa/app/workspace/strategies/1/42/summary:_default",
          });
        },
      ),
    );
    const { Wrapper } = createTestWrapper();
    render(<GeneResultsTab conversationId="conv-1" siteId="plasmodb" stepId={42} />, {
      wrapper: Wrapper,
    });

    expect(await screen.findByText("Secreted kinases")).toBeVisible();
    expect(screen.getByText("2 records")).toBeVisible();
    expect(screen.getByRole("link", { name: "PF3D7_0100100" })).toHaveAttribute(
      "href",
      "https://qa.plasmodb.org/plasmo.qa/app/record/gene/PF3D7_0100100",
    );
    expect(screen.getByRole("link", { name: "Download CSV" })).toHaveAttribute(
      "href",
      "/strategist/api/v1/exports/conversations/conv-1/result?format=csv&step=42",
    );

    await userEvent.click(screen.getByRole("button", { name: "Product" }));
    expect(requestedUrls.some((url) => url.includes("sortBy=gene_product"))).toBe(true);
  });
});
