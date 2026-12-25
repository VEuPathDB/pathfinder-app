import { test } from "node:test";
import assert from "node:assert/strict";

import { checkSource } from "./check-boundaries.mjs";

const rulesOf = (source, srcRelPath) =>
  checkSource(source, srcRelPath).map((v) => v.rule);

const imports = (...specifiers) =>
  specifiers.map((s) => `import { thing } from "${s}";`).join("\n");

test("an exception row admits the whole tree of the target feature", () => {
  assert.deepEqual(
    rulesOf(
      imports("@/features/strategy/graph/kind"),
      "features/conversation/rail/StrategyPanel.tsx",
    ),
    [],
  );
});

test("a cross-feature import with no exception row breaks rule 1", () => {
  const violations = checkSource(
    imports("@/features/eda/api/compute"),
    "features/conversation/rail/TasksPanel.tsx",
  );
  assert.deepEqual(
    violations.map((v) => v.rule),
    [1],
  );
  assert.match(violations[0].message, /Cross-feature import/);
  assert.equal(violations[0].line, 1);
});

test("an exception row admits one direction only", () => {
  assert.deepEqual(
    rulesOf(
      imports("@/features/conversation/ChatView"),
      "features/strategy/graph/components/CompactStrategyView.tsx",
    ),
    [1],
  );
});

test("a feature's own subtree is not a cross-feature edge", () => {
  assert.deepEqual(
    rulesOf(imports("@/features/eda/api/compute"), "features/eda/hooks/useCompute.ts"),
    [],
  );
});

test("an unlisted cross-feature import still breaks rule 1", () => {
  assert.deepEqual(
    rulesOf(imports("@/features/eda/EdaPanel"), "features/saved/SavedList.tsx"),
    [1],
  );
});

test("lib may not import a feature", () => {
  assert.deepEqual(
    rulesOf(imports("@/features/conversation/api/chat"), "lib/api/geneSets.ts"),
    [4],
  );
});

test("as any in production code breaks rule 2", () => {
  assert.deepEqual(
    rulesOf("const x = value as any;", "features/eda/utils/parse.ts"),
    [2],
  );
});

test("as any in a test file is left alone", () => {
  assert.deepEqual(
    rulesOf("const x = value as any;", "features/eda/utils/parse.test.ts"),
    [],
  );
});

test("a relative cross-feature import breaks rule 1", () => {
  const violations = checkSource(
    imports("../eda/api/compute"),
    "features/saved/SavedList.tsx",
  );
  assert.deepEqual(
    violations.map((v) => v.rule),
    [1],
  );
  assert.match(violations[0].message, /\.\.\/eda\/api\/compute/);
});

test("a relative same-feature import is allowed", () => {
  assert.deepEqual(rulesOf(imports("./kind"), "features/strategy/graph/layout.ts"), []);
});

test("relative imports from lib into features or state break rule 4", () => {
  assert.deepEqual(
    rulesOf(
      imports("../../features/eda/api/compute", "../../state/useSessionStore"),
      "lib/api/geneSets.ts",
    ),
    [4, 4],
  );
});

test("relative imports from state into features or app break rule 5", () => {
  assert.deepEqual(
    rulesOf(
      imports("../features/eda/api/compute", "../app/layout"),
      "state/useSessionStore.ts",
    ),
    [5, 5],
  );
});

test("a relative import escaping src breaks rule 3 in production but not tests", () => {
  assert.deepEqual(
    rulesOf(
      imports("../../../../packages/spec/audit_words.json"),
      "features/audit/format.ts",
    ),
    [3],
  );
  assert.deepEqual(
    rulesOf(imports("../../../vitest.msw-setup"), "features/audit/format.test.ts"),
    [],
  );
});
