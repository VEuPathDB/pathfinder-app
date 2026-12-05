export function callLine(
  action: string | null | undefined,
  result: string | null | undefined,
): string | null {
  const said = [action ?? "", result ?? ""].filter((part) => part !== "");
  return said.length === 0 ? null : said.join(", ");
}
