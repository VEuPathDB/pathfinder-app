import { defaultRemarkPlugins, type StreamdownProps } from "streamdown";

type MarkdownNode = { type: string; children?: MarkdownNode[] };

function htmlAsText(node: MarkdownNode): void {
  if (node.type === "html") node.type = "text";
  node.children?.forEach(htmlAsText);
}

function remarkHtmlAsText() {
  return (tree: MarkdownNode) => {
    htmlAsText(tree);
  };
}

export const textOnlyRemarkPlugins: NonNullable<StreamdownProps["remarkPlugins"]> = [
  ...Object.values(defaultRemarkPlugins),
  remarkHtmlAsText,
];
