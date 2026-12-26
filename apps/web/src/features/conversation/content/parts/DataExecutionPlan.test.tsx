/**
 * @vitest-environment jsdom
 */
import { describe, expect, it } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";

import { DataExecutionPlan } from "./DataExecutionPlan";

describe("DataExecutionPlan", () => {
  it("renders step statuses, progress count, optional notes, and toggles collapse", () => {
    render(
      <DataExecutionPlan
        data={{
          id: "plan-1",
          goal: "Find secreted Plasmodium kinases",
          steps: [
            {
              id: "s1",
              title: "Search kinase domains",
              status: "done",
              note: "42 genes matched",
            },
            {
              id: "s2",
              title: "Filter for signal peptide",
              status: "in_progress",
            },
            {
              id: "s3",
              title: "Check control sets",
              status: "failed",
              note: "0 overlap on negative controls",
            },
            {
              id: "s4",
              title: "Optional ortholog expansion",
              status: "skipped",
            },
            {
              id: "s5",
              title: "Summarize results",
              status: "pending",
            },
          ],
        }}
      />,
    );

    expect(screen.getByTestId("data-execution-plan")).toBeInTheDocument();
    expect(screen.getByText("Find secreted Plasmodium kinases")).toBeInTheDocument();
    expect(screen.getByText("2 of 5 steps")).toBeInTheDocument();
    expect(screen.getByTestId("plan-step-s1")).toHaveAttribute("data-status", "done");
    expect(screen.getByText("42 genes matched")).toBeInTheDocument();
    expect(screen.getByTestId("plan-step-s2")).toHaveAttribute(
      "data-status",
      "in_progress",
    );
    const failedStep = screen.getByTestId("plan-step-s3");
    expect(failedStep).toHaveAttribute("data-status", "failed");
    expect(failedStep.querySelector("svg.status-error-icon circle")).toHaveAttribute(
      "fill",
      "currentColor",
    );
    expect(failedStep.querySelector("svg.status-error-icon path")).toHaveAttribute(
      "stroke",
      "hsl(var(--destructive-foreground))",
    );
    expect(screen.getByTestId("plan-step-s4")).toHaveAttribute(
      "data-status",
      "skipped",
    );
    expect(screen.getByTestId("plan-step-s5")).toHaveAttribute(
      "data-status",
      "pending",
    );

    const toggle = screen.getByRole("button");
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByTestId("plan-step-s1")).toBeNull();
  });

  it("shows stale notice when wire payload is invalid", () => {
    render(<DataExecutionPlan data={{ missingGoal: true }} />);
    expect(screen.getByText(/Plan/)).toBeInTheDocument();
  });
});
