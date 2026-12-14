/** Return a compact badge label for a WDK combine operator. */
export function operatorBadge(operator: string): string {
  switch (operator) {
    case "INTERSECT":
      return "AND";
    case "UNION":
      return "OR";
    case "MINUS":
      return "NOT";
    case "RMINUS":
      return "NOT L";
    case "LONLY":
      return "LEFT";
    case "RONLY":
      return "RIGHT";
    case "COLOCATE":
      return "NEAR";
    default:
      return operator;
  }
}

const COMBINE_VERBS: Record<string, string> = {
  INTERSECT: "Intersect",
  UNION: "Union",
  MINUS: "Subtract",
  RMINUS: "Subtract left",
  LONLY: "Keep left only",
  RONLY: "Keep right only",
  COLOCATE: "Colocate",
};

/** Return a plain-English verb label for a WDK combine operator. */
export function plainCombineVerb(operator: string): string {
  return COMBINE_VERBS[operator] ?? operator;
}
