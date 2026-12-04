import assert from "node:assert/strict";
import { mkdir, mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { checkDocs } from "../skills/prod-bootstrap/assets/gates/check-docs.mjs";

const CONFIG_TEMPLATE_PATH = fileURLToPath(
  new URL(
    "../skills/prod-bootstrap/assets/gates/egm-docs.config.json.tmpl",
    import.meta.url,
  ),
);

async function makeFixtureRepo(files) {
  const dir = await mkdtemp(path.join(os.tmpdir(), "prod-skills-docs-"));
  for (const [rel, content] of Object.entries(files)) {
    const full = path.join(dir, rel);
    await mkdir(path.dirname(full), { recursive: true });
    await writeFile(full, content, "utf8");
  }
  return dir;
}

test("passes valid EGM repo with anchors, balanced-paren links, module READMEs, and indexed EN/ZH RFCs", async () => {
  const dir = await makeFixtureRepo({
    "README.md": "# Repo\n\nSee [Index](docs/README.md#l1-docs) and [Old](docs/guide_(old).md).\n",
    "src/core/README.md": "# Core\n\nImplemented today.\n",
    "docs/guide_(old).md": "# Old Guide\n",
    "docs/README.md":
      "# Docs\n\n## L1 Docs\n\n- [RFC EN](design/rfc-en.md)\n- [RFC ZH](design/rfc-zh.md)\n",
    "docs/design/rfc-en.md":
      "# RFC EN\n\n> **Status**: `EXPLORATORY / UNVERIFIED`\n> **Retirement**: Delete after 6 months.\n",
    "docs/design/rfc-zh.md":
      "# RFC ZH\n\n> **状态**：`EXPLORATORY / UNVERIFIED`\n> **退场条件**：超过六个月未触发即删除。\n",
  });
  try {
    const res = await checkDocs(dir);
    assert.deepEqual(res.failures, []);
    assert.equal(res.documents, 6);
  } finally {
    await rm(dir, { recursive: true, force: true });
  }
});

test("catches broken links, broken anchors, missing module README, and orphan RFC", async () => {
  const dir = await makeFixtureRepo({
    "README.md":
      '# Repo\n\n[Missing](docs/nope.md) [BadAnchor](docs/README.md#nonexistent) [QuotedParen](docs/missing_titled.md "note ) here") [Apostrophe](docs/owner\'s-guide.md)\n',
    "src/api/index.ts": "export const ok = true;\n",
    "docs/README.md": "# Docs\n",
    "docs/design/rfc-orphan.md": "# Orphan\n\nNo banner or retirement.\n",
  });
  try {
    const res = await checkDocs(dir);
    assert.ok(res.failures.some((f) => f.includes("missing or external link docs/nope.md")));
    assert.ok(res.failures.some((f) => f.includes("missing or external link docs/missing_titled.md")));
    assert.ok(res.failures.some((f) => f.includes("missing or external link docs/owner's-guide.md")));
    assert.ok(res.failures.some((f) => f.includes("missing heading anchor docs/README.md#nonexistent")));
    assert.ok(res.failures.some((f) => f.includes("src/api/README.md: missing EGM README.md")));
    assert.ok(res.failures.some((f) => f.includes("missing EXPLORATORY / UNVERIFIED banner")));
    assert.ok(res.failures.some((f) => f.includes("missing RFC retirement rule")));
    assert.ok(res.failures.some((f) => f.includes("orphan RFC not indexed")));
  } finally {
    await rm(dir, { recursive: true, force: true });
  }
});

test("supports custom readmeRequiredRoots and disabling RFC checks via egm-docs.config.json", async () => {
  const dir = await makeFixtureRepo({
    "egm-docs.config.json": JSON.stringify({
      readmeRequiredRoots: ["packages"],
      readmeMaxDepth: 1,
      rfc: { enabled: false },
    }),
    "packages/cli/README.md": "# CLI\n",
    "docs/design/rfc-draft.md": "# Unindexed draft allowed when rfc.enabled=false\n",
  });
  try {
    const res = await checkDocs(dir);
    assert.deepEqual(res.failures, []);
  } finally {
    await rm(dir, { recursive: true, force: true });
  }
});

test("skips installed .agents skills directory under default config and config template", async () => {
  const tmpl = await readFile(CONFIG_TEMPLATE_PATH, "utf8");
  for (const [label, extraFiles] of [
    ["default config", {}],
    ["egm-docs.config.json.tmpl", { "egm-docs.config.json": tmpl }],
  ]) {
    const dir = await makeFixtureRepo({
      "README.md": "# Repo\n",
      "docs/README.md": "# Docs\n",
      ".agents/skills/demo/SKILL.md":
        "# Demo Skill\n\nSee [Template Placeholder](assets/does-not-exist.md).\n",
      ...extraFiles,
    });
    try {
      const res = await checkDocs(dir);
      assert.deepEqual(res.failures, [], `expected .agents to be skipped under ${label}`);
      assert.equal(res.documents, 2, `expected .agents docs not counted under ${label}`);
    } finally {
      await rm(dir, { recursive: true, force: true });
    }
  }
});
