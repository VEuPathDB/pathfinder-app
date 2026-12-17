/**
 * @vitest-environment jsdom
 */
import { describe, expect, it } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";

import { DataCodeExecution } from "./DataCodeExecution";

describe("DataCodeExecution", () => {
  it("renders running state", () => {
    render(
      <DataCodeExecution
        data={{
          id: "run-1",
          status: "running",
          title: "Rank candidate genes",
          code: "print(len(df))",
        }}
      />,
    );

    expect(screen.getByTestId("data-code-execution")).toBeInTheDocument();
    expect(screen.getByText("Rank candidate genes")).toBeInTheDocument();
    expect(screen.getByText("Running...")).toBeInTheDocument();
    expect(screen.queryByTestId("code-execution-stdout")).toBeNull();
  });

  it("collapses code by default, reveals on click, and shows stdout, stderr, and figures underneath", () => {
    render(
      <DataCodeExecution
        data={{
          id: "run-2",
          status: "completed",
          title: "Compare log2FC across stages",
          language: "python",
          code: "# Compare log2FC\nprint('top: PF3D7_0100100')",
          stdout: "top: PF3D7_0100100",
          stderr: "warning: 2 missing rows dropped",
          images: [
            {
              dataUrl: "data:image/png;base64,iVBORw0KGgo=",
              mediaType: "image/png",
              alt: "Stage comparison plot",
            },
          ],
        }}
      />,
    );

    expect(screen.getByText("Done")).toBeInTheDocument();
    expect(screen.getByTestId("code-execution-stdout")).toHaveTextContent(
      "top: PF3D7_0100100",
    );
    expect(screen.getByTestId("code-execution-stderr")).toHaveTextContent(
      "warning: 2 missing rows dropped",
    );
    const img = screen.getByRole("img", { name: "Stage comparison plot" });
    expect(img).toHaveAttribute("src", "data:image/png;base64,iVBORw0KGgo=");
    expect(screen.queryByText(/# Compare log2FC/)).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Show code" }));
    expect(screen.getByRole("button", { name: "Hide code" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
    expect(screen.getByText(/print\('top: PF3D7_0100100'\)/)).toBeInTheDocument();
  });

  it("shows stale notice when wire payload is invalid", () => {
    render(<DataCodeExecution data={{ bad: true }} />);
    expect(screen.getByText(/Python analysis/)).toBeInTheDocument();
  });
});
