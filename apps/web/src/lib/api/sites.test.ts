import { describe, expect, it } from "vitest";
import type { SiteResponse } from "@strategist/shared";

import { SITE_AVAILABILITY_INTERVAL_MS, sitesOptions } from "./sites";

const healthySite: SiteResponse = {
  id: "plasmodb",
  name: "PlasmoDB",
  displayName: "PlasmoDB",
  baseUrl: "https://qa.plasmodb.org/plasmo.qa",
  projectId: "PlasmoDB",
  isPortal: false,
  siteOrigin: "https://qa.plasmodb.org",
  signInUrl: "https://qa.plasmodb.org/plasmo.qa/app/user/login",
  pageUrl: "https://qa.plasmodb.org/plasmo.qa/app",
  available: true,
  offersAudits: false,
};

function intervalFor(data: SiteResponse[] | undefined): number | false {
  const interval = sitesOptions().refetchInterval;
  if (typeof interval !== "function") {
    throw new Error("Expected sitesOptions().refetchInterval to be a function");
  }
  return interval({ state: { data } } as Parameters<typeof interval>[0]) ?? false;
}

describe("sitesOptions", () => {
  it("polls only while at least one site is unavailable", () => {
    const options = sitesOptions();

    expect(options.staleTime).toBe(SITE_AVAILABILITY_INTERVAL_MS);
    expect(intervalFor(undefined)).toBe(false);
    expect(intervalFor([healthySite])).toBe(false);
    expect(
      intervalFor([healthySite, { ...healthySite, id: "toxodb", available: false }]),
    ).toBe(SITE_AVAILABILITY_INTERVAL_MS);
  });
});
