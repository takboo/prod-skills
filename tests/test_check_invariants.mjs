import assert from "node:assert/strict";
import { createRequire } from "node:module";
import test from "node:test";
import {
  createNoAsyncInSyncTxRule,
  createNoDestructiveSqlRule,
  inspectInvariants,
  noInsecureTlsRule,
  noNonportablePgidKillRule,
} from "../skills/repo-bootstrap/assets/gates/check-invariants.mjs";

async function resolveBabelParser() {
  try {
    const mod = await import("@babel/parser");
    return mod.parse;
  } catch {
    // Allow zero-install verification when NODE_PATH supplies @babel/parser
    if (process.env.BABEL_PARSER_PATH) {
      const req = createRequire(import.meta.url);
      return req(process.env.BABEL_PARSER_PATH).parse;
    }
    throw new Error(
      "@babel/parser not found. Install devDependencies or set BABEL_PARSER_PATH to run AST invariant tests.",
    );
  }
}

const REVIEWED_SQL =
  "CREATE TABLE orders_next(id TEXT PRIMARY KEY); INSERT INTO orders_next SELECT * FROM orders; DROP TABLE orders; ALTER TABLE orders_next RENAME TO orders;";

const RULES = [
  noInsecureTlsRule,
  noNonportablePgidKillRule,
  createNoDestructiveSqlRule({
    prodTables: ["users", "orders"],
    reviewedMigrations: [{ file: "src/db/migrate.ts", sql: REVIEWED_SQL }],
  }),
  createNoAsyncInSyncTxRule({ txHelpers: ["atomic"] }),
];

test("negative fixtures: catches TLS, PGID, destructive SQL variants, and async sync tx", async () => {
  const parse = await resolveBabelParser();

  const tlsErrs = await inspectInvariants(
    "src/net.ts",
    'const o = { rejectUnauthorized: false }; process.env.NODE_TLS_REJECT_UNAUTHORIZED = "0";',
    RULES,
    process.cwd(),
    parse,
  );
  assert.deepEqual(
    tlsErrs.map((e) => e.rule),
    ["no-insecure-tls", "no-insecure-tls"],
  );

  const pgidErrs = await inspectInvariants(
    "src/proc.ts",
    'const c1 = "kill -KILL -- -123"; const c2 = `kill -s TERM -${pid}`;',
    RULES,
    process.cwd(),
    parse,
  );
  assert.deepEqual(
    pgidErrs.map((e) => e.rule),
    ["no-nonportable-pgid-kill", "no-nonportable-pgid-kill"],
  );

  const sqlErrs = await inspectInvariants(
    "src/db/bad.ts",
    `
      const a = "DELETE FROM main.\\"users\\"";
      const b = "WITH cte AS (SELECT 1) DELETE FROM orders RETURNING id";
      const c = "DROP TABLE IF EXISTS users";
      const d = \`${REVIEWED_SQL} -- \${extra}\`;
      const e = "DROP TABLE temp_staging, main.orders";
    `,
    RULES,
    process.cwd(),
    parse,
  );
  assert.deepEqual(
    sqlErrs.map((e) => e.rule),
    [
      "no-destructive-prod-sql",
      "no-destructive-prod-sql",
      "no-destructive-prod-sql",
      "no-destructive-prod-sql",
      "no-destructive-prod-sql",
    ],
  );

  const txErrs = await inspectInvariants(
    "src/db/tx.ts",
    "atomic(async () => { await fetch('https://example.com'); });",
    RULES,
    process.cwd(),
    parse,
  );
  assert.deepEqual(
    txErrs.map((e) => e.rule),
    ["no-async-in-sync-tx"],
  );
});

test("positive fixtures: allows safe TLS, portable kill, WHERE deletes, exact reviewed migration, and non-JS files", async () => {
  const parse = await resolveBabelParser();

  const okSrc = `
    const opts = { rejectUnauthorized: true };
    const cmd = "kill -KILL -123";
    const del = "DELETE FROM users WHERE id = ?";
    const sel = "SELECT 'DELETE FROM users' AS note";
    atomic(() => 42);
  `;
  assert.deepEqual(
    await inspectInvariants("src/safe.ts", okSrc, RULES, process.cwd(), parse),
    [],
  );

  assert.deepEqual(
    await inspectInvariants(
      "src/db/migrate.ts",
      `const sql = "${REVIEWED_SQL}";`,
      RULES,
      process.cwd(),
      parse,
    ),
    [],
  );

  // Explicit scan boundary: ignores standalone .sh / .py files
  assert.deepEqual(
    await inspectInvariants(
      "scripts/run.sh",
      "kill -KILL -- -123",
      RULES,
      process.cwd(),
      parse,
    ),
    [],
  );
});
