import { describe, expect, it } from "vitest";
import { nameJoint } from "./nameJoint";

describe("nameJoint", () => {
  it("writes a colon after a name", () => {
    expect(nameJoint("Protein Coding Only")).toBe("Protein Coding Only: ");
  });

  it.each([
    ["Exon Count >=", "Exon Count >= "],
    ["Exon Count <=", "Exon Count <= "],
    ["Floor =", "Floor = "],
    ["Score >", "Score > "],
    ["Score <", "Score < "],
    ["Minor allele frequency >= ", "Minor allele frequency >= "],
  ])("writes one space after %j, which ends in a relation", (name, joint) => {
    expect(nameJoint(name)).toBe(joint);
  });
});
