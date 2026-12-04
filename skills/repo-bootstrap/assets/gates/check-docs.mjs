import { realpathSync } from "node:fs";
import { readdir, readFile, stat } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const DEFAULT_ROOT = process.cwd();

export const DEFAULT_CONFIG = {
  skipDirs: [
    ".git",
    ".agents",
    "node_modules",
    "dist",
    "artifacts",
    ".local",
    ".venv",
    "target",
    "test-results",
    "playwright-report",
  ],
  readmeRequiredRoots: ["src"],
  readmeMaxDepth: 1,
  docsIndexPath: "docs/README.md",
  rfc: {
    enabled: true,
    dir: "docs/design",
    prefix: "rfc-",
    bannerRegex:
      "^>\\s*\\*\\*(?:状态|Status)\\*\\*[^\\n]*EXPLORATORY / UNVERIFIED",
    retirementRegex:
      "^>\\s*\\*\\*[^*\\n]*(?:强制清理|退场条件|Retirement)[^*\\n]*\\*\\*[:：]\\s*\\S+",
  },
};

function mergeConfig(base, override = {}) {
  return {
    ...base,
    ...override,
    skipDirs: override.skipDirs ?? base.skipDirs,
    readmeRequiredRoots:
      override.readmeRequiredRoots ?? base.readmeRequiredRoots,
    rfc: {
      ...base.rfc,
      ...(override.rfc ?? {}),
    },
  };
}

export async function loadConfig(rootDir, explicitConfig = null) {
  if (explicitConfig) return mergeConfig(DEFAULT_CONFIG, explicitConfig);
  const cfgPath = path.join(path.resolve(rootDir), "egm-docs.config.json");
  try {
    const raw = await readFile(cfgPath, "utf8");
    return mergeConfig(DEFAULT_CONFIG, JSON.parse(raw));
  } catch (err) {
    if (err && err.code === "ENOENT") return mergeConfig(DEFAULT_CONFIG);
    throw err;
  }
}

function readInlineCodeSpan(text, start) {
  let ticks = 1;
  while (text[start + ticks] === "`") ticks++;
  let i = start + ticks;
  while (i < text.length) {
    if (text[i] === "`") {
      let run = 1;
      while (text[i + run] === "`") run++;
      if (run === ticks) {
        let code = text.slice(start + ticks, i);
        if (
          code.length >= 2 &&
          code.startsWith(" ") &&
          code.endsWith(" ") &&
          /[^ ]/.test(code)
        ) {
          code = code.slice(1, -1);
        }
        return { end: i + ticks, code };
      }
      i += run;
    } else {
      i += 1;
    }
  }
  return { end: start + ticks, code: null };
}

function replaceInlineCodeSpans(text, replacer) {
  let out = "";
  let i = 0;
  while (i < text.length) {
    if (text[i] === "`") {
      const span = readInlineCodeSpan(text, i);
      out += span.code === null ? text.slice(i, span.end) : replacer(span.code);
      i = span.end;
      continue;
    }
    out += text[i];
    i += 1;
  }
  return out;
}

function stripBlockquotePrefix(line, maxDepth = Number.POSITIVE_INFINITY) {
  let rest = line;
  let depth = 0;
  while (depth < maxDepth) {
    const match = rest.match(/^ {0,3}>[ \t]?/);
    if (!match) break;
    depth += 1;
    rest = rest.slice(match[0].length);
  }
  return { depth, rest };
}

function stripLeadingFrontmatter(lines) {
  if (lines.length < 3 || !/^---[ \t]*$/.test(lines[0])) return lines;
  let hasYamlKey = false;
  for (let i = 1; i < lines.length; i++) {
    if (/^(?:---|\.\.\.)[ \t]*$/.test(lines[i])) {
      return hasYamlKey ? lines.slice(i + 1) : lines;
    }
    if (/^ {0,3}#{1,6}[ \t]/.test(lines[i])) return lines;
    if (/^[A-Za-z0-9_-]+[ \t]*:/.test(lines[i])) hasYamlKey = true;
  }
  return lines;
}

function indentWidth(text) {
  let width = 0;
  for (const ch of text) {
    if (ch === " ") width += 1;
    else if (ch === "\t") width += 4 - (width % 4);
    else break;
  }
  return width;
}

function stripListPrefix(text) {
  let rest = text;
  let inList = false;
  let listIndent = 0;
  while (true) {
    const match = rest.match(/^[ \t]*(?:[-+*]|\d+[.)])[ \t]+/);
    if (!match) break;
    inList = true;
    for (const ch of match[0]) {
      listIndent += ch === "\t" ? 4 - (listIndent % 4) : 1;
    }
    rest = rest.slice(match[0].length);
  }
  return { inList, listIndent, rest };
}

function isBlankMarkdownLine(line) {
  return /^(?: {0,3}>[ \t]?)*[ \t]*$/.test(line);
}

function isFenceOpener(line, activeListIndent = 0, activeListQuoteDepth = 0) {
  const { depth, rest } = stripBlockquotePrefix(line);
  const { inList, listIndent, rest: afterList } = stripListPrefix(rest);
  if (inList) {
    const openMatch = afterList.match(/^[ \t]*(`{3,}|~{3,})(.*)$/);
    if (!openMatch) return null;
    if (openMatch[1][0] === "`" && openMatch[2].includes("`")) return null;
    return {
      char: openMatch[1][0],
      len: openMatch[1].length,
      quoteDepth: depth,
      inList: true,
      listIndent,
    };
  }
  const lineIndent = indentWidth(rest);
  const continuesList =
    activeListIndent > 0 &&
    depth === activeListQuoteDepth &&
    lineIndent >= activeListIndent &&
    lineIndent <= activeListIndent + 3;
  const openMatch = rest.match(
    continuesList ? /^[ \t]*(`{3,}|~{3,})(.*)$/ : /^ {0,3}(`{3,}|~{3,})(.*)$/,
  );
  if (!openMatch) return null;
  if (openMatch[1][0] === "`" && openMatch[2].includes("`")) return null;
  return {
    char: openMatch[1][0],
    len: openMatch[1].length,
    quoteDepth: depth,
    inList: continuesList,
    listIndent: continuesList ? activeListIndent : 0,
  };
}

function isHeadingOrListRest(rest) {
  return (
    /^ {0,3}#{1,6}(?:[ \t]|$)/.test(rest) ||
    /^[ \t]*(?:[-+*]|\d+[.)])[ \t]+/.test(rest)
  );
}

function hasClosingBackticksInBlock(
  lines,
  startLineIdx,
  startCol,
  ticks,
  quoteDepth,
) {
  for (let li = startLineIdx; li < lines.length; li++) {
    const line = lines[li];
    let i = li === startLineIdx ? startCol : 0;
    if (li > startLineIdx) {
      if (isBlankMarkdownLine(line) || isFenceOpener(line)) return false;
      const { depth, rest } = stripBlockquotePrefix(line);
      if (depth !== quoteDepth || isHeadingOrListRest(rest)) return false;
    }
    while (i < line.length) {
      if (line[i] === "`") {
        let run = 1;
        while (line[i + run] === "`") run++;
        if (run === ticks) return true;
        i += run;
      } else {
        i += 1;
      }
    }
  }
  return false;
}

function stripNonVisibleMarkdown(markdown) {
  const lines = stripLeadingFrontmatter(
    markdown.replace(/\r\n?/g, "\n").split("\n"),
  );
  const visibleLines = [];
  let fenceChar = "";
  let fenceLen = 0;
  let fenceQuoteDepth = 0;
  let fenceInList = false;
  let fenceListIndent = 0;
  let activeListIndent = 0;
  let activeListQuoteDepth = 0;
  let inHtmlComment = false;
  let openTicks = 0;
  let inlineQuoteDepth = 0;

  for (let lineIdx = 0; lineIdx < lines.length; lineIdx++) {
    const line = lines[lineIdx];

    if (fenceChar) {
      const { depth, rest } = stripBlockquotePrefix(line, fenceQuoteDepth);
      const exitedQuote = fenceQuoteDepth > 0 && depth < fenceQuoteDepth;
      const exitedList =
        fenceInList &&
        !isBlankMarkdownLine(line) &&
        indentWidth(rest) < fenceListIndent;
      if (exitedQuote || exitedList) {
        fenceChar = "";
        fenceLen = 0;
        fenceQuoteDepth = 0;
        fenceInList = false;
        fenceListIndent = 0;
        activeListIndent = 0;
        visibleLines.push("");
      } else {
        const closeMatch = rest.match(
          fenceInList
            ? /^[ \t]*(`{3,}|~{3,})[ \t]*$/
            : /^ {0,3}(`{3,}|~{3,})[ \t]*$/,
        );
        const closeIndentOk =
          !fenceInList || indentWidth(rest) <= fenceListIndent + 3;
        if (
          closeMatch &&
          closeIndentOk &&
          closeMatch[1][0] === fenceChar &&
          closeMatch[1].length >= fenceLen
        ) {
          fenceChar = "";
          fenceLen = 0;
          fenceQuoteDepth = 0;
          fenceInList = false;
          fenceListIndent = 0;
        }
        visibleLines.push("");
        continue;
      }
    }

    if (!inHtmlComment) {
      const opener = isFenceOpener(
        line,
        activeListIndent,
        activeListQuoteDepth,
      );
      if (opener) {
        fenceChar = opener.char;
        fenceLen = opener.len;
        fenceQuoteDepth = opener.quoteDepth;
        fenceInList = opener.inList;
        fenceListIndent = opener.listIndent;
        activeListIndent = opener.inList ? opener.listIndent : 0;
        activeListQuoteDepth = opener.quoteDepth;
        openTicks = 0;
        visibleLines.push("");
        continue;
      }
    }

    const { depth, rest } = stripBlockquotePrefix(line);
    if (!inHtmlComment) {
      const { inList, listIndent } = stripListPrefix(rest);
      if (inList) {
        activeListIndent = listIndent;
        activeListQuoteDepth = depth;
      } else if (
        !isBlankMarkdownLine(line) &&
        (depth !== activeListQuoteDepth || indentWidth(rest) < activeListIndent)
      ) {
        activeListIndent = 0;
      }
    }
    if (
      openTicks > 0 &&
      (isBlankMarkdownLine(line) ||
        depth !== inlineQuoteDepth ||
        isHeadingOrListRest(rest))
    ) {
      openTicks = 0;
    }

    let out = "";
    let i = 0;
    while (i < line.length) {
      if (inHtmlComment) {
        const endIdx = line.indexOf("-->", i);
        if (endIdx === -1) break;
        inHtmlComment = false;
        i = endIdx + 3;
        continue;
      }
      if (openTicks > 0) {
        if (line[i] === "`") {
          let run = 1;
          while (line[i + run] === "`") run++;
          out += line.slice(i, i + run);
          i += run;
          if (run === openTicks) openTicks = 0;
          continue;
        }
        out += line[i];
        i += 1;
        continue;
      }
      if (line[i] === "`") {
        let run = 1;
        while (line[i + run] === "`") run++;
        out += line.slice(i, i + run);
        i += run;
        if (hasClosingBackticksInBlock(lines, lineIdx, i, run, depth)) {
          openTicks = run;
          inlineQuoteDepth = depth;
        }
        continue;
      }
      if (line.startsWith("<!--", i)) {
        const endIdx = line.indexOf("-->", i + 4);
        if (endIdx === -1) {
          inHtmlComment = true;
          break;
        }
        i = endIdx + 3;
        continue;
      }
      out += line[i];
      i += 1;
    }
    if (/^ {0,3}#{1,6}(?:[ \t]|$)/.test(rest)) {
      openTicks = 0;
    }
    visibleLines.push(out);
  }

  return visibleLines.join("\n");
}

function maskInlineCodeSpans(text) {
  const lines = text.split("\n");
  const out = [];
  let block = [];
  let blockDepth = 0;

  const flushBlock = () => {
    if (block.length === 0) return;
    const masked = replaceInlineCodeSpans(block.join("\n"), (code) => {
      const safe = code.replace(/[[\]():\r\n]/g, "_");
      return safe.length > 0 ? safe : "CODE";
    });
    out.push(masked);
    block = [];
  };

  for (const line of lines) {
    if (isBlankMarkdownLine(line)) {
      flushBlock();
      out.push(line);
      continue;
    }
    const { depth, rest } = stripBlockquotePrefix(line);
    if (/^ {0,3}#{1,6}(?:[ \t]|$)/.test(rest)) {
      flushBlock();
      block.push(line);
      blockDepth = depth;
      flushBlock();
      continue;
    }
    if (
      block.length > 0 &&
      (depth !== blockDepth || /^[ \t]*(?:[-+*]|\d+[.)])[ \t]+/.test(rest))
    ) {
      flushBlock();
    }
    if (block.length === 0) blockDepth = depth;
    block.push(line);
  }
  flushBlock();

  return out.join("\n");
}

function slugifyHeading(rawHeading) {
  const trimmed = rawHeading
    .trim()
    .replace(/[ \t]+#+[ \t]*$/, "")
    .trim();
  const codeSpans = [];
  const protectedText = replaceInlineCodeSpans(trimmed, (code) => {
    const token = `\uE000${codeSpans.length}\uE001`;
    codeSpans.push(code);
    return token;
  });

  const plain = protectedText
    .replace(/!\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
    .replace(/!\[([^\]]*)\]\[[^\]]*\]/g, "$1")
    .replace(/\[([^\]]+)\]\[[^\]]*\]/g, "$1")
    .replace(/<\/?[a-zA-Z][^>]*>/g, "")
    .replace(/(?<![\p{L}\p{N}_])__([\s\S]+?)__(?![\p{L}\p{N}_])/gu, "$1")
    .replace(/(?<![\p{L}\p{N}_])_([^_]+)_(?![\p{L}\p{N}_])/gu, "$1")
    .replace(/\\([\\`*_{}[\]()#+\-.!~|<>])/g, "$1")
    .replace(/\uE000(\d+)\uE001/g, (_, idx) => codeSpans[Number(idx)]);

  return plain
    .trim()
    .toLowerCase()
    .replace(/[^\p{L}\p{M}\p{N} _-]/gu, "")
    .replace(/ /g, "-");
}

function isSetextContentLine(line) {
  if (/^[ \t]*$/.test(line)) return false;
  if (/^(?: {4}|\t)/.test(line)) return false;
  if (/^ {0,3}(?:>|#{1,6}(?:[ \t]|$)|\|)/.test(line)) return false;
  if (/^ {0,3}(?:[-+*]|\d+[.)])[ \t]+/.test(line)) return false;
  if (/^ {0,3}(?:(\*|-|_)[ \t]*){3,}$/.test(line)) return false;
  if (/^ {0,3}\[[^\]]+\]:[ \t]*\S/.test(line)) return false;
  if (/^ {0,3}<\/?[a-zA-Z][^>]*>[ \t]*$/.test(line)) return false;
  return true;
}

function extractHeadingSlugsFromVisible(visibleMarkdown) {
  const slugs = new Set();
  const counts = new Map();
  let paragraphLines = [];
  let paragraphQuoteDepth = 0;

  const addHeading = (rawText) => {
    const base = slugifyHeading(rawText);
    if (!base) return;
    let candidate = base;
    let suffix = counts.get(base) ?? 0;
    while (slugs.has(candidate)) {
      suffix += 1;
      candidate = `${base}-${suffix}`;
    }
    counts.set(base, suffix);
    slugs.add(candidate);
  };

  for (const line of visibleMarkdown.split("\n")) {
    const { depth, rest } = stripBlockquotePrefix(line);
    const atxMatch = rest.match(/^ {0,3}#{1,6}[ \t]+(.+?)[ \t]*$/);
    if (atxMatch) {
      paragraphLines = [];
      addHeading(atxMatch[1]);
      continue;
    }
    if (
      paragraphLines.length > 0 &&
      depth === paragraphQuoteDepth &&
      /^ {0,3}(?:=+|-+)[ \t]*$/.test(rest)
    ) {
      addHeading(paragraphLines.join(" "));
      paragraphLines = [];
      continue;
    }
    if (isSetextContentLine(rest)) {
      if (paragraphLines.length > 0 && depth !== paragraphQuoteDepth) {
        paragraphLines = [];
      }
      paragraphQuoteDepth = depth;
      paragraphLines.push(rest.trim());
    } else {
      paragraphLines = [];
    }
  }

  return slugs;
}

function parseLinkTarget(raw) {
  let target = raw.trim();
  if (target.startsWith("<")) {
    const close = target.indexOf(">");
    if (close !== -1) target = target.slice(1, close);
  } else {
    const titleMatch = target.match(/^(\S+)\s+["'(]/);
    if (titleMatch) target = titleMatch[1];
  }
  return target;
}

function normalizeRefLabel(label) {
  return label
    .trim()
    .replace(/[ \t\r\n]+/g, " ")
    .toLowerCase();
}

function isMultilineRefDestination(trimmed) {
  if (!trimmed) return false;
  if (/^(?:[-+*]|\d+[.)])[ \t]/.test(trimmed)) return false;
  if (/^(?:#{1,6}(?:[ \t]|$)|>|`{3,}|~{3,})/.test(trimmed)) return false;
  return /^(?:<[^<>\r\n]+>|\S+)(?:[ \t]+(?:"[^"]*"|'[^']*'|\([^)]*\)))?$/.test(
    trimmed,
  );
}

function readInlineDestination(body, openParenIdx) {
  let i = openParenIdx + 1;
  while (i < body.length && (body[i] === " " || body[i] === "\t")) i++;

  // Step 1: parse link destination only (never treat quotes inside bare paths as title delimiters)
  let destEnd = i;
  if (body[i] === "<") {
    const closeAngle = body.indexOf(">", i + 1);
    if (closeAngle === -1) return null;
    destEnd = closeAngle + 1;
  } else {
    let parenDepth = 0;
    let j = i;
    while (j < body.length) {
      if (body[j] === "\\") {
        j += 2;
        continue;
      }
      if (body[j] === " " || body[j] === "\t" || body[j] === "\n") break;
      if (body[j] === "(") {
        parenDepth++;
      } else if (body[j] === ")") {
        if (parenDepth === 0) break;
        parenDepth--;
      }
      j++;
    }
    if (parenDepth !== 0) return null;
    destEnd = j;
  }

  // Step 2: skip whitespace, optional quoted/parenthesized title, then expect closing ')'
  let j = destEnd;
  while (j < body.length && (body[j] === " " || body[j] === "\t" || body[j] === "\n")) j++;
  if (j < body.length && (body[j] === '"' || body[j] === "'")) {
    const quote = body[j++];
    while (j < body.length && body[j] !== quote) {
      if (body[j] === "\\") j += 2;
      else j++;
    }
    if (j >= body.length) return null;
    j++; // consume closing quote
    while (j < body.length && (body[j] === " " || body[j] === "\t" || body[j] === "\n")) j++;
  } else if (j < body.length && body[j] === "(") {
    let titleDepth = 1;
    j++;
    while (j < body.length && titleDepth > 0) {
      if (body[j] === "\\") j += 2;
      else {
        if (body[j] === "(") titleDepth++;
        else if (body[j] === ")") titleDepth--;
        j++;
      }
    }
    if (titleDepth !== 0) return null;
    while (j < body.length && (body[j] === " " || body[j] === "\t" || body[j] === "\n")) j++;
  }

  if (body[j] !== ")") return null;
  return { raw: body.slice(i, destEnd), end: j + 1 };
}

function extractMarkdownLinks(visibleMarkdown) {
  const linkScannable = maskInlineCodeSpans(visibleMarkdown);
  const lines = linkScannable.split("\n");
  const refDefs = new Map();
  const bodyLines = [];

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const { depth: defDepth, rest: defRest } = stripBlockquotePrefix(line);
    const defMatch = defRest.match(/^ {0,3}\[([^\]]+)\]:[ \t]*(.*)$/);
    if (defMatch) {
      const label = normalizeRefLabel(defMatch[1]);
      let rawDest = defMatch[2].trim();
      if (!rawDest && i + 1 < lines.length) {
        const { depth: nextDepth, rest: nextRest } = stripBlockquotePrefix(
          lines[i + 1],
        );
        const trimmedNext = nextRest.trim();
        if (nextDepth === defDepth && isMultilineRefDestination(trimmedNext)) {
          rawDest = trimmedNext;
          i += 1;
        }
      }
      const target = parseLinkTarget(rawDest);
      if (label && target && !refDefs.has(label)) {
        refDefs.set(label, target);
      }
      if (rawDest) continue;
    }
    bodyLines.push(line);
  }

  const body = bodyLines.join("\n");
  const targets = [];
  let pos = 0;
  while (pos < body.length) {
    const openBracket = body.indexOf("[", pos);
    if (openBracket === -1) break;
    const closeBracket = body.indexOf("]", openBracket + 1);
    if (closeBracket === -1) break;
    const linkText = body.slice(openBracket + 1, closeBracket);
    const nextChar = body[closeBracket + 1];
    if (nextChar === "(") {
      const parsed = readInlineDestination(body, closeBracket + 1);
      if (parsed) {
        const target = parseLinkTarget(parsed.raw);
        if (target) targets.push(target);
        pos = parsed.end;
        continue;
      }
    } else if (nextChar === "[") {
      const closeRef = body.indexOf("]", closeBracket + 2);
      if (closeRef !== -1) {
        const refLabel = body.slice(closeBracket + 2, closeRef);
        const label = normalizeRefLabel(refLabel || linkText);
        const target = refDefs.get(label);
        if (target) targets.push(target);
        pos = closeRef + 1;
        continue;
      }
    } else {
      const label = normalizeRefLabel(linkText);
      const target = refDefs.get(label);
      if (target) targets.push(target);
    }
    pos = closeBracket + 1;
  }

  return targets;
}

function safeDecodeURIComponent(value) {
  try {
    return { ok: true, value: decodeURIComponent(value) };
  } catch {
    return { ok: false, value: "" };
  }
}

async function checkRequiredReadmes(root, relRoot, maxDepth, skipSet, failures) {
  async function recurse(currentDir, depth) {
    if (depth > maxDepth) return;
    const entries = await readdir(currentDir, { withFileTypes: true }).catch(
      () => [],
    );
    for (const entry of entries) {
      if (!entry.isDirectory() || skipSet.has(entry.name)) continue;
      const subDir = path.join(currentDir, entry.name);
      const readmePath = path.join(subDir, "README.md");
      const relReadme = path.relative(root, readmePath).replaceAll("\\", "/");
      const info = await stat(readmePath).catch(() => null);
      if (!info?.isFile()) {
        failures.add(`${relReadme}: missing EGM README.md`);
      } else {
        const content = await readFile(readmePath, "utf8");
        if (content.trim().length === 0) {
          failures.add(`${relReadme}: empty README.md`);
        }
      }
      if (depth < maxDepth) {
        await recurse(subDir, depth + 1);
      }
    }
  }
  await recurse(path.join(root, relRoot), 1);
}

export async function checkDocs(rootDir = DEFAULT_ROOT, explicitConfig = null) {
  const root = path.resolve(rootDir);
  const config = await loadConfig(root, explicitConfig);
  const skipSet = new Set(config.skipDirs ?? []);
  const failureSet = new Set();
  const headingCache = new Map();
  let documents = 0;
  let links = 0;
  let anchors = 0;

  async function getHeadingSlugs(filePath) {
    let slugs = headingCache.get(filePath);
    if (!slugs) {
      const content = await readFile(filePath, "utf8");
      slugs = extractHeadingSlugsFromVisible(stripNonVisibleMarkdown(content));
      headingCache.set(filePath, slugs);
    }
    return slugs;
  }

  async function walk(directory) {
    for (const entry of await readdir(directory, { withFileTypes: true })) {
      if (skipSet.has(entry.name)) continue;
      const filename = path.join(directory, entry.name);
      if (entry.isDirectory()) {
        await walk(filename);
      } else if (entry.name.endsWith(".md")) {
        documents++;
        const relFile = path.relative(root, filename).replaceAll("\\", "/");
        const markdown = await readFile(filename, "utf8");
        if (entry.name === "README.md" && markdown.trim().length === 0) {
          failureSet.add(`${relFile}: empty README.md`);
        }
        const visibleMarkdown = stripNonVisibleMarkdown(markdown);
        headingCache.set(
          filename,
          extractHeadingSlugsFromVisible(visibleMarkdown),
        );

        for (const target of extractMarkdownLinks(visibleMarkdown)) {
          if (/^(https?:|mailto:)/i.test(target)) continue;

          const hashIndex = target.indexOf("#");
          const rawFilePart =
            hashIndex === -1 ? target : target.slice(0, hashIndex);
          const rawAnchorPart =
            hashIndex === -1 ? null : target.slice(hashIndex + 1);

          links++;

          let resolved = filename;
          let targetIsMarkdown = true;
          if (rawFilePart.length > 0) {
            const decodedFile = safeDecodeURIComponent(rawFilePart);
            if (!decodedFile.ok) {
              failureSet.add(`${relFile}: malformed link encoding ${target}`);
              continue;
            }
            resolved = path.resolve(path.dirname(filename), decodedFile.value);
            const targetStat = await stat(resolved).catch(() => null);
            if (
              !(
                resolved === root || resolved.startsWith(`${root}${path.sep}`)
              ) ||
              !targetStat
            ) {
              failureSet.add(`${relFile}: missing or external link ${target}`);
              continue;
            }
            targetIsMarkdown = targetStat.isFile() && resolved.endsWith(".md");
          }

          if (rawAnchorPart !== null && targetIsMarkdown) {
            anchors++;
            const decodedAnchor = safeDecodeURIComponent(rawAnchorPart);
            if (!decodedAnchor.ok) {
              failureSet.add(`${relFile}: malformed anchor encoding ${target}`);
              continue;
            }
            const normalizedAnchor = decodedAnchor.value.trim().toLowerCase();
            const targetSlugs = await getHeadingSlugs(resolved);
            if (!normalizedAnchor || !targetSlugs.has(normalizedAnchor)) {
              failureSet.add(`${relFile}: missing heading anchor ${target}`);
            }
          }
        }
      }
    }
  }

  await walk(root);

  const maxDepth = Number(config.readmeMaxDepth ?? 1);
  for (const relRoot of config.readmeRequiredRoots ?? []) {
    await checkRequiredReadmes(root, relRoot, maxDepth, skipSet, failureSet);
  }

  if (config.rfc?.enabled) {
    const rfcDir = path.join(root, config.rfc.dir ?? "docs/design");
    const rfcPrefix = config.rfc.prefix ?? "rfc-";
    const entries = await readdir(rfcDir, { withFileTypes: true }).catch(
      () => [],
    );
    const rfcFiles = entries.filter(
      (entry) =>
        entry.isFile() &&
        entry.name.startsWith(rfcPrefix) &&
        entry.name.endsWith(".md"),
    );
    if (rfcFiles.length > 0) {
      const rfcBannerRe = new RegExp(config.rfc.bannerRegex, "m");
      const rfcRetirementRe = new RegExp(config.rfc.retirementRegex, "m");
      const docsIndexPath = path.join(
        root,
        config.docsIndexPath ?? "docs/README.md",
      );
      const docsIndexDir = path.dirname(docsIndexPath);
      const docsIndex = await readFile(docsIndexPath, "utf8").catch(() => null);
      const indexedTargets = new Set();
      if (docsIndex !== null) {
        const visibleIndex = stripNonVisibleMarkdown(docsIndex);
        for (const target of extractMarkdownLinks(visibleIndex)) {
          if (/^(https?:|mailto:|#)/i.test(target)) continue;
          const decodedFile = safeDecodeURIComponent(target.split("#")[0]);
          if (!decodedFile.ok) continue;
          indexedTargets.add(path.resolve(docsIndexDir, decodedFile.value));
        }
      }
      for (const entry of rfcFiles) {
        const fullPath = path.join(rfcDir, entry.name);
        const rel = path.relative(root, fullPath).replaceAll("\\", "/");
        const visibleContent = stripNonVisibleMarkdown(
          await readFile(fullPath, "utf8"),
        );
        if (!rfcBannerRe.test(visibleContent)) {
          failureSet.add(`${rel}: missing EXPLORATORY / UNVERIFIED banner`);
        }
        if (!rfcRetirementRe.test(visibleContent)) {
          failureSet.add(`${rel}: missing RFC retirement rule`);
        }
        if (!indexedTargets.has(fullPath)) {
          failureSet.add(
            `${rel}: orphan RFC not indexed in ${config.docsIndexPath ?? "docs/README.md"}`,
          );
        }
      }
    }
  }

  return { documents, links, anchors, failures: [...failureSet] };
}

if (
  process.argv[1] &&
  import.meta.url === pathToFileURL(realpathSync(process.argv[1])).href
) {
  const targetRoot = process.argv[2]
    ? path.resolve(process.argv[2])
    : fileURLToPath(new URL("../", import.meta.url));
  const { documents, links, anchors, failures } = await checkDocs(targetRoot);
  if (failures.length) {
    console.error(failures.join("\n"));
    process.exitCode = 1;
  } else {
    console.info(
      `PASS: ${documents} Markdown documents, ${links} local links, ${anchors} heading anchors`,
    );
  }
}
