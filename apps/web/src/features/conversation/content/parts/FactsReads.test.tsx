/**
 * @vitest-environment jsdom
 */
import { afterEach, describe, expect, it } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import type { TurnFacts } from "@strategist/shared";

import { DataFacts } from "./DataFacts";
import { facts } from "./factsFixture";

const PLASMO_RECORD = "https://qa.plasmodb.org/plasmo.qa/app/record/gene";

afterEach(cleanup);

describe("the facts a read without a strategy step shows", () => {
  it("draws a count that no card shows, as the server wrote it", () => {
    const data: TurnFacts = facts({
      recordNoun: "gene",
      countRows: ["Signal peptide: 479 genes"],
      comparisons: [
        {
          onItsCard: false,
          variants: [{ label: "Signal peptide", geneCount: 479 }],
        },
        {
          onItsCard: true,
          variants: [{ label: "On its card", geneCount: 12 }],
        },
      ],
    });
    render(<DataFacts data={data} />);

    expect(screen.getAllByTestId("facts-count").map((row) => row.textContent)).toEqual([
      "Signal peptide: 479 genes",
    ]);
  });

  it("draws merged step membership checks in a table with linked genes", () => {
    const records = ["PF3D7_1315100", "PF3D7_0500900", "PF3D7_1444500"].map((id) => ({
      recordId: id,
      url: `${PLASMO_RECORD}/${id}`,
    }));
    const data: TurnFacts = facts({
      memberships: [
        {
          searchLabel: "Signal peptide",
          records: records.slice(0, 2),
          held: ["PF3D7_1315100"],
          unread: [],
        },
        {
          searchLabel: "Signal peptide",
          records,
          held: ["PF3D7_1315100"],
          unread: ["PF3D7_1444500"],
        },
      ],
    });
    render(<DataFacts data={data} />);

    const membership = screen.getByTestId("facts-membership");
    expect(membership).toHaveTextContent("Step membership checks");
    const rows = within(membership).getAllByTestId("facts-membership-row");
    expect(rows).toHaveLength(1);
    const cells = [...rows[0]!.querySelectorAll("td")].map((td) => td.textContent);
    expect(cells).toEqual([
      "Signal peptide",
      "PF3D7_1315100",
      "PF3D7_0500900",
      "PF3D7_1444500",
    ]);
    expect(
      within(membership)
        .getByRole("link", { name: "PF3D7_0500900" })
        .getAttribute("href"),
    ).toBe(`${PLASMO_RECORD}/PF3D7_0500900`);
  });

  it("draws an audit finding with its certainty and its evidence", () => {
    const data: TurnFacts = facts({
      reads: [
        {
          title: "Finding 1 of audit run 16bffc57-95c8-4ed1-9e61-4813cdcd0e09",
          rows: [
            { label: "finding error title", value: "Splice site shifted" },
            { label: "finding certainty", value: "medium" },
            { label: "evidence kind", value: "confirmation" },
            { label: "evidence status", value: "stored" },
          ],
        },
      ],
    });
    render(<DataFacts data={data} />);

    const audit = screen.getByTestId("facts-read");
    expect(
      within(audit).getByText(/^Finding 1 of audit run 16bffc57/).textContent,
    ).toBe("Finding 1 of audit run 16bffc57-95c8-4ed1-9e61-4813cdcd0e09");
    expect(
      within(audit)
        .getAllByTestId("facts-read-row")
        .map((row) => row.textContent),
    ).toEqual([
      "finding error title: Splice site shifted",
      "finding certainty: medium",
      "evidence kind: confirmation",
      "evidence status: stored",
    ]);
  });

  it("draws a table row that names a record once, titled by its link", () => {
    const groups = "https://qa.orthomcl.org/orthomcl.qa/app/record/group";
    const data: TurnFacts = facts({
      reads: Array.from({ length: 20 }, (_, index) => {
        const id = `OG9r1_00304${String(index).padStart(2, "0")}`;
        return {
          title: id,
          rows: [{ label: "Members", value: "146" }],
          record: { recordId: id, url: `${groups}/${id}` },
        };
      }),
    });
    render(<DataFacts data={data} />);

    const reads = screen.getAllByTestId("facts-read");
    expect(reads.length).toBe(20);
    expect(screen.queryAllByTestId("facts-source")).toEqual([]);
    expect(
      within(reads[7] ?? document.body)
        .getByRole("link", { name: "OG9r1_0030407" })
        .getAttribute("href"),
    ).toBe(`${groups}/OG9r1_0030407`);
  });
});
