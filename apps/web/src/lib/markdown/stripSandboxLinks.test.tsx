/**
 * @vitest-environment jsdom
 */
import { render } from "@testing-library/react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { describe, expect, it } from "vitest";

import { modelMarkdownComponents } from "@/lib/markdown/modelImage";

import { remarkStripSandboxLinks } from "./stripSandboxLinks";

function renderWithModelComponents(markdown: string) {
  return render(
    <ReactMarkdown
      remarkPlugins={[remarkGfm, remarkStripSandboxLinks]}
      components={modelMarkdownComponents}
    >
      {markdown}
    </ReactMarkdown>,
  );
}

describe("remarkStripSandboxLinks", () => {
  it("removes standalone sandbox images and download links without leaving orphan prose or empty paragraphs", () => {
    const { container } = renderWithModelComponents(
      [
        "Found **116 genes**.",
        "",
        "![Scatter plot of protein length versus TM-domain count](sandbox:/mnt/data/plot.png)",
        "",
        "[Download the scatter plot](sandbox:/mnt/data/plot.png)",
      ].join("\n"),
    );

    expect(container.textContent).toBe("Found 116 genes.");
    expect(container.querySelectorAll("p")).toHaveLength(1);
    expect(container.querySelectorAll("a")).toHaveLength(0);
    expect(container.querySelectorAll("img")).toHaveLength(0);
  });

  it("strips case-insensitive SANDBOX: links inside inline text while keeping surrounding words", () => {
    const { container } = renderWithModelComponents(
      "Computed Spearman rho = 0.41 ([Download figure](SANDBOX:/mnt/data/scatter.png)) for all rows.",
    );

    expect(container.textContent).toBe("Computed Spearman rho = 0.41 () for all rows.");
    expect(container.querySelectorAll("a")).toHaveLength(0);
  });

  it("preserves non-sandbox links and images for normal Markdown safety handling", () => {
    const { container } = render(
      <ReactMarkdown remarkPlugins={[remarkGfm, remarkStripSandboxLinks]}>
        {[
          "See [PF3D7_1475400](https://qa.plasmodb.org/plasmo.qa/app/record/gene/PF3D7_1475400).",
          "",
          "Read [the review](http://evil.example) and ![pathway figure](https://example.invalid/p.png).",
        ].join("\n")}
      </ReactMarkdown>,
    );

    const links = [...container.querySelectorAll("a")];
    expect(links.map((a) => a.getAttribute("href"))).toEqual([
      "https://qa.plasmodb.org/plasmo.qa/app/record/gene/PF3D7_1475400",
      "http://evil.example",
    ]);
    expect(container.querySelectorAll("img")).toHaveLength(1);
  });
});
