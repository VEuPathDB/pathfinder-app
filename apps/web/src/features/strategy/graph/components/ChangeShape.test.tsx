/**
 * @vitest-environment jsdom
 */
import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import type { Step } from "@strategist/shared";

import { ChangeShape } from "./ChangeShape";

const leaf = (id: string): Step => ({ id, displayName: id, estimatedSize: 10 });

const combine = (id: string, primary: string, secondary: string): Step => ({
  id,
  displayName: "Intersect",
  operator: "INTERSECT",
  primaryInputStepId: primary,
  secondaryInputStepId: secondary,
  estimatedSize: 5,
});

const TWELVE_STEPS: Step[] = [
  leaf("s1"),
  leaf("s2"),
  combine("c2", "s1", "s2"),
  leaf("s4"),
  { ...leaf("s5"), estimatedSize: 9 },
  combine("c4", "s4", "s5"),
  leaf("s6"),
  combine("c3", "c4", "s6"),
  leaf("s3"),
  combine("c5", "c3", "s3"),
  combine("c1", "c2", "c5"),
  { id: "t1", displayName: "Orthologs", primaryInputStepId: "c1", estimatedSize: 7 },
];

describe("ChangeShape", () => {
  it("draws a twelve step nested strategy on one line around its deep change", () => {
    render(
      <ChangeShape
        steps={TWELVE_STEPS}
        rootStepId="t1"
        marks={new Map([["s5", "changed"]])}
      />,
    );

    const shape = screen.getByTestId("change-shape");
    expect(shape).toHaveTextContent("+3(((109)+1)+1)>7");
    expect(
      [...shape.querySelectorAll("[data-mark]")].map((box) =>
        box.getAttribute("data-mark"),
      ),
    ).toEqual(["kept", "changed", "kept"]);
  });
});
