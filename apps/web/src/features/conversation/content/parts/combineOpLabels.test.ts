import { describe, expect, test } from "vitest";
import { COMBINE_OP_LABELS } from "@strategist/shared";

import fixture from "../../../../../../../packages/spec/operations_parity.json";

describe("COMBINE_OP_LABELS", () => {
  test("names every operator the way the api names its combine", () => {
    expect(COMBINE_OP_LABELS).toEqual(fixture.combine_labels);
  });
});
