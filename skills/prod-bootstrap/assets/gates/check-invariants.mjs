/**
 * Parameterized JS/TS/JSX AST invariant scanner engine (prod-skills).
 *
 * Scan boundary: scans `.js`, `.jsx`, `.ts`, `.tsx`, and `.mjs` files under
 * configured `includeDirs` (default: `["src", "scripts"]`). Does NOT scan
 * standalone `.sh` or `.py` scripts — polyglot repos should register native
 * static checks per language in `docs/workflow.md`.
 */
import { realpathSync } from "node:fs";
import { readdir, readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const NONPORTABLE_PGID_KILL_RE =
  /\bkill\s+(?:-(?:[A-Z0-9]+|s\s+[A-Z0-9]+)\s+--\s+-|-s\s+[A-Z0-9]+\s+-)/;

export const normalizeRel = (filename, rootDir = process.cwd()) =>
  (path.isAbsolute(filename) ? path.relative(rootDir, filename) : filename)
    .replaceAll("\\", "/")
    .replace(/^\.\//, "");

export const keyName = (node) =>
  node?.type === "Identifier"
    ? node.name
    : node?.type === "StringLiteral"
      ? node.value
      : null;

export const staticString = (node) =>
  node?.type === "StringLiteral"
    ? node.value
    : node?.type === "TemplateLiteral" && (node.expressions?.length ?? 0) === 0
      ? (node.quasis?.[0]?.value.cooked ?? node.quasis?.[0]?.value.raw ?? null)
      : null;

export const propKeyName = (prop) =>
  prop?.computed ? staticString(prop.key) : keyName(prop?.key);

export const memberName = (member) =>
  member?.computed ? staticString(member.property) : keyName(member?.property);

export const isZero = (node) =>
  (node?.type === "StringLiteral" && node.value === "0") ||
  (node?.type === "NumericLiteral" && node.value === 0);

export const literalText = (node) =>
  node?.type === "StringLiteral"
    ? node.value
    : node?.type === "NumericLiteral" || node?.type === "BooleanLiteral"
      ? String(node.value)
      : null;

export function walkAst(node, visitor) {
  if (!node || typeof node !== "object") return;
  visitor(node);
  for (const [k, v] of Object.entries(node)) {
    if (["loc", "start", "end", "comments", "tokens"].includes(k)) continue;
    if (Array.isArray(v)) {
      for (const item of v) walkAst(item, visitor);
    } else if (v && typeof v === "object") {
      walkAst(v, visitor);
    }
  }
}

export function tokenizeSqlStatements(sql) {
  const stmts = [];
  let cur = [];
  let depth = 0;
  for (let i = 0; i < sql.length; ) {
    const ch = sql[i];
    const next = sql[i + 1];
    if (/\s/.test(ch)) {
      i++;
    } else if (ch === "-" && next === "-") {
      i += 2;
      while (i < sql.length && sql[i] !== "\n") i++;
    } else if (ch === "/" && next === "*") {
      i += 2;
      while (i < sql.length && !(sql[i] === "*" && sql[i + 1] === "/")) i++;
      i += 2;
    } else if (ch === "'") {
      i++;
      while (i < sql.length) {
        if (sql[i] === "'" && sql[i + 1] === "'") i += 2;
        else if (sql[i] === "'") {
          i++;
          break;
        } else i++;
      }
      cur.push({ type: "str", value: "" });
    } else if (ch === '"' || ch === "`" || ch === "[") {
      const end = ch === "[" ? "]" : ch;
      let val = "";
      i++;
      while (i < sql.length) {
        if (sql[i] === end && end !== "]" && sql[i + 1] === end) {
          val += end;
          i += 2;
        } else if (sql[i] === end) {
          i++;
          break;
        } else {
          val += sql[i++];
        }
      }
      cur.push({ type: "ident", value: val.toLowerCase() });
    } else if (ch === "(" || ch === ")") {
      depth = ch === "(" ? depth + 1 : Math.max(0, depth - 1);
      cur.push({ type: "paren", value: ch });
      i++;
    } else if (ch === ";" && depth === 0) {
      if (cur.length) stmts.push(cur);
      cur = [];
      i++;
    } else if (ch === ".") {
      cur.push({ type: "dot", value: "." });
      i++;
    } else if (ch === ",") {
      cur.push({ type: "comma", value: "," });
      i++;
    } else if (/[A-Za-z_]/.test(ch)) {
      let end = i + 1;
      while (end < sql.length && /[A-Za-z0-9_$]/.test(sql[end])) end++;
      cur.push({ type: "word", value: sql.slice(i, end).toLowerCase() });
      i = end;
    } else {
      i++;
    }
  }
  if (cur.length) stmts.push(cur);
  return stmts;
}

export function readTableTarget(tokens, idx) {
  const isName = (t) => t?.type === "word" || t?.type === "ident";
  if (!isName(tokens[idx])) return null;
  if (tokens[idx + 1]?.type === "dot" && isName(tokens[idx + 2])) {
    return { name: tokens[idx + 2].value, next: idx + 3 };
  }
  return { name: tokens[idx].value, next: idx + 1 };
}

function skipParenGroup(tokens, idx) {
  if (tokens[idx]?.type !== "paren" || tokens[idx].value !== "(") return idx;
  let depth = 0;
  let i = idx;
  for (; i < tokens.length; i++) {
    if (tokens[i].type === "paren") {
      depth += tokens[i].value === "(" ? 1 : -1;
      if (depth === 0) return i + 1;
    }
  }
  return i;
}

export function mainStatementStart(tokens) {
  if (tokens[0]?.type !== "word" || tokens[0].value !== "with") return 0;
  let i = 1;
  if (tokens[i]?.type === "word" && tokens[i].value === "recursive") i++;
  while (i < tokens.length) {
    if (tokens[i]?.type !== "word" && tokens[i]?.type !== "ident") return 0;
    i++;
    i = skipParenGroup(tokens, i);
    if (tokens[i]?.type !== "word" || tokens[i].value !== "as") return 0;
    i++;
    if (
      tokens[i]?.type === "word" &&
      tokens[i].value === "not" &&
      tokens[i + 1]?.type === "word" &&
      tokens[i + 1].value === "materialized"
    ) {
      i += 2;
    } else if (
      tokens[i]?.type === "word" &&
      tokens[i].value === "materialized"
    ) {
      i++;
    }
    if (tokens[i]?.type !== "paren" || tokens[i].value !== "(") return 0;
    i = skipParenGroup(tokens, i);
    if (tokens[i]?.type === "comma") {
      i++;
      continue;
    }
    return i;
  }
  return 0;
}

export function hasOuterWhere(tokens, startIdx) {
  let depth = 0;
  for (let i = startIdx; i < tokens.length; i++) {
    const t = tokens[i];
    if (t.type === "paren") depth += t.value === "(" ? 1 : -1;
    else if (depth === 0 && t.type === "word") {
      if (t.value === "where") return true;
      if (t.value === "returning") return false;
    }
  }
  return false;
}

export const AST_HELPERS = {
  normalizeRel,
  keyName,
  staticString,
  propKeyName,
  memberName,
  isZero,
  literalText,
  walkAst,
  tokenizeSqlStatements,
  readTableTarget,
  mainStatementStart,
  hasOuterWhere,
};

function matchesPrefix(rel, includePrefixes) {
  if (!includePrefixes || includePrefixes.length === 0) return true;
  return includePrefixes.some((p) => rel.startsWith(p));
}

export function noInsecureTlsRule({ ast, report }) {
  walkAst(ast, (node) => {
    if (node.type === "ObjectProperty") {
      const name = propKeyName(node);
      if (
        name === "rejectUnauthorized" &&
        node.value?.type === "BooleanLiteral" &&
        node.value.value === false
      ) {
        report(
          node.loc.start.line,
          "no-insecure-tls",
          "rejectUnauthorized: false is forbidden",
        );
      }
      if (name === "NODE_TLS_REJECT_UNAUTHORIZED" && isZero(node.value)) {
        report(
          node.loc.start.line,
          "no-insecure-tls",
          "Disabling NODE_TLS_REJECT_UNAUTHORIZED is forbidden",
        );
      }
    } else if (
      node.type === "AssignmentExpression" &&
      node.left?.type === "MemberExpression" &&
      memberName(node.left) === "NODE_TLS_REJECT_UNAUTHORIZED" &&
      isZero(node.right)
    ) {
      report(
        node.loc.start.line,
        "no-insecure-tls",
        "Disabling NODE_TLS_REJECT_UNAUTHORIZED is forbidden",
      );
    }
  });
}

/**
 * Checks embedded shell command strings inside JS/TS/JSX files only.
 * Does NOT scan standalone `.sh` files (use ShellCheck for shell scripts).
 */
export function noNonportablePgidKillRule({ ast, report }) {
  const checkText = (text, line) => {
    if (NONPORTABLE_PGID_KILL_RE.test(text)) {
      report(
        line,
        "no-nonportable-pgid-kill",
        "Non-portable PGID kill syntax (kill -SIG -- -PGID or kill -s SIG -PGID) breaks dash/BSD /bin/sh; use kill -KILL -PGID",
      );
    }
  };
  walkAst(ast, (node) => {
    if (node.type === "StringLiteral") {
      checkText(node.value, node.loc.start.line);
    } else if (node.type === "TemplateLiteral") {
      let folded = "";
      for (let i = 0; i < node.quasis.length; i++) {
        folded += node.quasis[i].value.cooked ?? node.quasis[i].value.raw;
        if (i < (node.expressions?.length ?? 0)) {
          const lit = literalText(node.expressions[i]);
          folded += lit !== null ? lit : " __EXPR__ ";
        }
      }
      checkText(folded, node.loc.start.line);
    }
  });
}

export function createNoDestructiveSqlRule({
  prodTables = [],
  reviewedMigrations = [],
  includePrefixes = ["src/"],
} = {}) {
  const tableSet = new Set(prodTables.map((t) => t.toLowerCase()));
  return function noDestructiveSqlRule({ rel, ast, report }) {
    if (!matchesPrefix(rel, includePrefixes) || tableSet.size === 0) return;

    const checkSql = (text, line, hasExpr) => {
      const normalized = text.replace(/\s+/g, " ").trim();
      const isReviewed =
        !hasExpr &&
        reviewedMigrations.some(
          (m) => m.file === rel && m.sql.replace(/\s+/g, " ").trim() === normalized,
        );
      for (const tokens of tokenizeSqlStatements(text)) {
        const head = mainStatementStart(tokens);
        if (
          tokens[head]?.type === "word" &&
          tokens[head].value === "delete" &&
          tokens[head + 1]?.type === "word" &&
          tokens[head + 1].value === "from"
        ) {
          const target = readTableTarget(tokens, head + 2);
          if (
            target &&
            tableSet.has(target.name) &&
            !hasOuterWhere(tokens, target.next)
          ) {
            report(
              line,
              "no-destructive-prod-sql",
              `Unqualified DELETE FROM production table "${target.name}" is forbidden`,
            );
          }
        } else if (
          tokens[head]?.type === "word" &&
          tokens[head].value === "drop" &&
          tokens[head + 1]?.type === "word" &&
          tokens[head + 1].value === "table"
        ) {
          let idx = head + 2;
          if (
            tokens[idx]?.type === "word" &&
            tokens[idx].value === "if" &&
            tokens[idx + 1]?.type === "word" &&
            tokens[idx + 1].value === "exists"
          ) {
            idx += 2;
          }
          while (idx < tokens.length) {
            const target = readTableTarget(tokens, idx);
            if (!target) break;
            if (tableSet.has(target.name) && !isReviewed) {
              report(
                line,
                "no-destructive-prod-sql",
                `DROP TABLE on production table "${target.name}" is forbidden outside reviewed lossless migration`,
              );
            }
            if (tokens[target.next]?.type === "comma") {
              idx = target.next + 1;
            } else {
              break;
            }
          }
        }
      }
    };

    walkAst(ast, (node) => {
      if (node.type === "StringLiteral") {
        checkSql(node.value, node.loc.start.line, false);
      } else if (node.type === "TemplateLiteral") {
        const joined = node.quasis
          .map((q) => q.value.cooked ?? q.value.raw)
          .join(" __EXPR__ ");
        checkSql(
          joined,
          node.loc.start.line,
          (node.expressions?.length ?? 0) > 0,
        );
      }
    });
  };
}

export function createNoAsyncInSyncTxRule({
  txHelpers = ["atomic"],
  includePrefixes = ["src/"],
} = {}) {
  const helperSet = new Set(txHelpers);
  return function noAsyncInSyncTxRule({ rel, ast, report }) {
    if (!matchesPrefix(rel, includePrefixes) || helperSet.size === 0) return;
    walkAst(ast, (node) => {
      if (
        node.type === "CallExpression" &&
        node.callee?.type === "Identifier" &&
        helperSet.has(node.callee.name)
      ) {
        for (const arg of node.arguments ?? []) {
          if (
            (arg?.type === "ArrowFunctionExpression" ||
              arg?.type === "FunctionExpression") &&
            arg.async === true
          ) {
            report(
              arg.loc.start.line,
              "no-async-in-sync-tx",
              `Async callback is forbidden inside synchronous transaction helper ${node.callee.name}()`,
            );
          }
        }
      }
    });
  };
}

export async function inspectInvariants(
  filename,
  source,
  rules,
  rootDir = process.cwd(),
  parserFn = null,
) {
  const rel = normalizeRel(filename, rootDir);
  const errors = [];
  if (!/\.(?:[tj]sx?|mjs)$/.test(rel)) return errors;

  let parse = parserFn;
  if (!parse) {
    const mod = await import("@babel/parser");
    parse = mod.parse;
  }

  const plugins = [
    ...(/\.tsx?$/.test(rel) ? ["typescript"] : []),
    ...(/\.[tj]sx$/.test(rel) ? ["jsx"] : []),
  ];
  const ast = parse(source, { sourceType: "module", plugins });
  const report = (line, rule, message) =>
    errors.push({ file: rel, line, rule, message });

  const ctx = { rel, source, ast, report, helpers: AST_HELPERS };
  for (const rule of rules) {
    rule(ctx);
  }
  return errors;
}

async function collectControlledFiles(dir) {
  const entries = await readdir(dir, { withFileTypes: true });
  const out = [];
  for (const entry of entries) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) out.push(...(await collectControlledFiles(full)));
    else if (/\.(?:[tj]sx?|mjs)$/.test(entry.name)) out.push(full);
  }
  return out;
}

export async function checkInvariants(
  rootDir = process.cwd(),
  { includeDirs = ["src", "scripts"], rules = [noInsecureTlsRule], parserFn = null } = {},
) {
  const root = path.resolve(rootDir);
  const files = [];
  for (const relDir of includeDirs) {
    const fullDir = path.join(root, relDir);
    try {
      files.push(...(await collectControlledFiles(fullDir)));
    } catch (err) {
      if (err && err.code !== "ENOENT") throw err;
    }
  }
  const errors = [];
  for (const file of files) {
    const source = await readFile(file, "utf8");
    errors.push(
      ...(await inspectInvariants(file, source, rules, root, parserFn)),
    );
  }
  return { files: files.length, errors };
}

if (
  process.argv[1] &&
  import.meta.url === pathToFileURL(realpathSync(process.argv[1])).href
) {
  const root = fileURLToPath(new URL("../", import.meta.url));
  const rulesPath = path.join(root, "scripts", "invariants.rules.mjs");
  const mod = await import(pathToFileURL(rulesPath).href);
  const { files, errors } = await checkInvariants(root, {
    includeDirs: mod.INCLUDE_DIRS ?? ["src", "scripts"],
    rules: mod.RULES ?? [],
  });
  if (errors.length) {
    for (const e of errors)
      console.error(`${e.file}:${e.line} [${e.rule}] ${e.message}`);
    process.exitCode = 1;
  } else {
    console.info(`PASS: invariant source rules in ${files} controlled files`);
  }
}
