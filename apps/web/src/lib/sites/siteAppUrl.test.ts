import { describe, expect, it } from "vitest";
import type { SiteResponse } from "@strategist/shared";

import { siteAppUrl, siteGeneUrl, siteSearchUrl } from "./siteAppUrl";

function site(baseUrl: string): SiteResponse {
  return {
    id: "toxodb",
    name: "ToxoDB",
    displayName: "ToxoDB (Toxoplasma)",
    baseUrl,
    projectId: "ToxoDB",
    isPortal: false,
    siteOrigin: "https://qa.toxodb.org",
    signInUrl: "https://qa.toxodb.org/toxo.qa/app/user/login",
    pageUrl: "https://qa.toxodb.org/toxo.qa/app/strategist",
    available: true,
    unavailableReason: null,
    offersAudits: false,
  };
}

describe("siteAppUrl", () => {
  it("is the website a service base URL serves", () => {
    expect(siteAppUrl(site("https://qa.toxodb.org/toxo.qa/service"), "/app/x")).toBe(
      "https://qa.toxodb.org/toxo.qa/app/x",
    );
  });

  it("keeps a base URL that names no service path", () => {
    expect(siteAppUrl(site("https://qa.toxodb.org/toxo.qa"), "/app/x")).toBe(
      "https://qa.toxodb.org/toxo.qa/app/x",
    );
  });

  it("builds a search form URL from recordType and searchName", () => {
    expect(
      siteSearchUrl(
        site("https://qa.toxodb.org/toxo.qa/service"),
        "transcript",
        "GenesWithSignalPeptide",
      ),
    ).toBe(
      "https://qa.toxodb.org/toxo.qa/app/search/transcript/GenesWithSignalPeptide",
    );
  });

  it("builds a gene record URL on genomics sites and returns null on orthomcl", () => {
    expect(
      siteGeneUrl(site("https://qa.toxodb.org/toxo.qa/service"), "TGME49_200010"),
    ).toBe("https://qa.toxodb.org/toxo.qa/app/record/gene/TGME49_200010");
    expect(
      siteGeneUrl(
        {
          ...site("https://qa.orthomcl.org/orthomcl.qa/service"),
          id: "orthomcl",
          name: "OrthoMCL",
        },
        "OG6_100001",
      ),
    ).toBe(null);
  });
});
