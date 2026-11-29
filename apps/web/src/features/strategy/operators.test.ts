import { describe, expect, test } from "vitest";
import { combineOpEnum } from "@strategist/shared";
import { RETIRED_OPERATOR_LABELS, isOperatorLabel, operatorLabel } from "./operators";

import fixture from "../../../../../packages/spec/operations_parity.json";

describe("operatorLabel", () => {
  test("names every operator the way the api names its combine", () => {
    const labels = Object.fromEntries(
      Object.values(combineOpEnum).map((op) => [op, operatorLabel(op)]),
    );

    expect(labels).toEqual(fixture.combine_labels);
    expect(labels["RMINUS"]).toBe("Right minus");
    expect(labels["COLOCATE"]).toBe("Colocate");
  });

  test("names an operator it does not know by its value", () => {
    expect(operatorLabel("XOR")).toBe("XOR");
    expect(operatorLabel("toString")).toBe("toString");
  });
});

describe("isOperatorLabel", () => {
  test("a label an earlier release gave is not a researcher's name", () => {
    expect(RETIRED_OPERATOR_LABELS).toEqual(fixture.retired_combine_labels);
    expect(RETIRED_OPERATOR_LABELS.map(isOperatorLabel)).toEqual([true, true]);
  });

  test("a name a researcher gave is not a label", () => {
    expect(isOperatorLabel("Kinases not in the apicoplast")).toBe(false);
  });
});
