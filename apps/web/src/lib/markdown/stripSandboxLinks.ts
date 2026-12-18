interface MdastNode {
  type: string;
  url?: string;
  value?: string;
  children?: MdastNode[];
}

const SANDBOX_PROTOCOL = /^sandbox:/i;

function isSandboxReference(node: MdastNode): boolean {
  return (
    (node.type === "link" || node.type === "image") &&
    typeof node.url === "string" &&
    SANDBOX_PROTOCOL.test(node.url.trim())
  );
}

function isBlankParagraph(node: MdastNode): boolean {
  if (node.type !== "paragraph") return false;
  const children = node.children ?? [];
  return children.every(
    (child) => child.type === "text" && (child.value ?? "").trim() === "",
  );
}

function stripNodeChildren(node: MdastNode): void {
  if (!Array.isArray(node.children)) return;
  const kept: MdastNode[] = [];
  for (const child of node.children) {
    if (isSandboxReference(child)) continue;
    stripNodeChildren(child);
    if (isBlankParagraph(child)) continue;
    kept.push(child);
  }
  node.children = kept;
}

/**
 * Strip dead `sandbox:` links and images emitted by server-side sandboxes,
 * pruning paragraphs that become empty so orphan alt/download prose disappears.
 */
export function remarkStripSandboxLinks() {
  return (tree: MdastNode): void => {
    stripNodeChildren(tree);
  };
}
