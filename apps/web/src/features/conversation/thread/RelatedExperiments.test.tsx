/**
 * @vitest-environment jsdom
 */
import { cleanup, render, screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it } from "vitest";
import type { SiteResponse } from "@strategist/shared/generated/types/SiteResponse";

import { createTestWrapper } from "@/lib/query/testing";

import { server } from "../../../../vitest.msw-setup";
import type { OtherSiteExperiment } from "./otherSites";
import { RelatedExperiments } from "./RelatedExperiments";

function site(id: string, pageUrl: string, isPortal = false): SiteResponse {
  const origin = new URL(pageUrl).origin;
  return {
    id,
    name: id,
    displayName: id,
    baseUrl: `${origin}/service`,
    projectId: id,
    isPortal,
    siteOrigin: origin,
    signInUrl: `${origin}/app/user/login`,
    pageUrl,
    available: true,
    unavailableReason: null,
    offersAudits: false,
  };
}

const EXPERIMENT: OtherSiteExperiment = {
  site: "toxodb",
  datasetId: "DS_0a1b2c",
  line: "Oocyst RNA-seq (transcriptomics)",
};

describe("RelatedExperiments portal link", () => {
  afterEach(cleanup);

  it.each([
    [
      "QA",
      "https://qa.veupathdb.org/veupathdb.qa/app/strategist",
      "https://qa.veupathdb.org/veupathdb.qa/app/strategist/conversation",
    ],
    [
      "non-QA",
      "https://portal.example.org/veupathdb/app/strategist",
      "https://portal.example.org/veupathdb/app/strategist/conversation",
    ],
  ])(
    "links to the %s VEuPathDB Strategist portal conversation page",
    async (_env, portalPageUrl, expectedHref) => {
      server.use(
        http.get("http://localhost:3000/strategist/api/v1/sites", () =>
          HttpResponse.json([
            site(
              "plasmodb",
              "https://plasmodb.example.org/plasmo/app/strategist",
              false,
            ),
            site("veupathdb", portalPageUrl, true),
          ]),
        ),
      );
      const { Wrapper } = createTestWrapper();
      render(<RelatedExperiments experiments={[EXPERIMENT]} />, { wrapper: Wrapper });

      const link = await screen.findByRole("link", { name: "VEuPathDB Strategist" });
      expect(link).toHaveAttribute("href", expectedHref);
      expect(
        screen.getByText(/To take advantage of similar datasets across sites/),
      ).toBeInTheDocument();
    },
  );
});
