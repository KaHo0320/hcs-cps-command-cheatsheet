#!/usr/bin/env node
// Dependency-free regression checks for the browser search kernel.
// Run: node tests/test_search.mjs

import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const require = createRequire(import.meta.url);
const engine = require(path.join(ROOT, "js", "search.js"));

const sandbox = { window: {} };
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(ROOT, "data", "search-index.js"), "utf8"), sandbox);
const index = sandbox.window.HCS_SEARCH;

let passed = 0;
function check(name, condition, detail) {
  if (!condition) throw new Error(`FAIL ${name}${detail === undefined ? "" : `: ${detail}`}`);
  passed += 1;
  console.log(`PASS ${name}`);
}
function run(query, options) {
  return engine.search(index, query, options);
}

check("index metadata reports 49 commands and 11 chapters", index.meta.commandCount === 49 && index.meta.chapterCount === 11);
check("index holds 49 commands and 36 searchable manual sections", index.commands.length === 49 && index.sections.length === 36);

const empty = run("");
check("empty query returns no command or section hits", empty.totalCommands === 0 && empty.totalSections === 0 && empty.commands.length === 0 && empty.sections.length === 0);
check("whitespace-only query behaves like empty query", run(" \t\n  ").totalCommands === 0);

const exact = run("template-list");
check("exact command query finds all matching commands and manual sections", exact.totalCommands === 7 && exact.totalSections === 11, `${exact.totalCommands}/${exact.totalSections}`);
check("exact command name ranks first", exact.commands[0].name === "cps template-list", exact.commands[0].name);
check("command result links to its generated page", exact.commands[0].path === "c/cps-template-list.html", exact.commands[0].path);

const natural = run("怎么查主机");
check("Chinese natural-language query expands into useful command hits", natural.totalCommands === 27 && natural.totalSections === 29, `${natural.totalCommands}/${natural.totalSections}`);
check("怎么查主机 recommends read-only host-list first", natural.commands[0].name === "cps host-list" && natural.commands[0].risk === "read", natural.commands[0].name);

const startTemplate = run("启动模板");
check("启动模板 maps Chinese intent to template-instance operations", startTemplate.totalCommands === 2 && startTemplate.totalSections === 4, `${startTemplate.totalCommands}/${startTemplate.totalSections}`);
check("启动模板 surfaces mixed/high-risk instance operation first", startTemplate.commands[0].name === "cps host-template-instance-operate" && startTemplate.commands[0].risk === "mixed", startTemplate.commands[0].name);
check("启动模板 keeps the read-only instance-list command as the alternative", startTemplate.commands[1].name === "cps template-instance-list");

const hostcfg = run("hostcfg");
check("hostcfg keyword family returns all 16 commands and 22 manual sections", hostcfg.totalCommands === 16 && hostcfg.totalSections === 22, `${hostcfg.totalCommands}/${hostcfg.totalSections}`);
check("hostcfg query starts with the read-only list command", hostcfg.commands[0].name === "cps hostcfg-list" && hostcfg.commands[0].risk === "read", hostcfg.commands[0].name);

const flag = run("--host");
check("--host flag query keeps the leading hyphens and returns 18 commands", flag.totalCommands === 18, String(flag.totalCommands));
check("--host flag hits reference the actual flag", flag.commands.every((cmd) => `${cmd.usage}\n${cmd.descriptionPlain}\n${cmd.keywords}\n${cmd.searchText}`.includes("--host")));

const commit = run("commit");
check("commit finds its exact command and manual references", commit.totalCommands === 23 && commit.totalSections === 23 && commit.commands[0].name === "cps commit", `${commit.totalCommands}/${commit.totalSections}/${commit.commands[0].name}`);
check("generic commit results include commands needing cps commit", commit.commands.some((cmd) => cmd.commit === true));

const sectionOnly = run("避坑清单");
check("manual-only term returns one section and no command hits", sectionOnly.totalCommands === 0 && sectionOnly.totalSections === 1, `${sectionOnly.totalCommands}/${sectionOnly.totalSections}`);
check("manual-only result links to the pitfalls chapter", sectionOnly.sections[0].path === "manual/chapter-10.html", sectionOnly.sections[0].path);

const missing = run("不存在xyz");
check("unknown term returns an honest empty result", missing.totalCommands === 0 && missing.totalSections === 0 && missing.commands.length === 0 && missing.sections.length === 0);

const limited = run("template-list", { limitCommands: 2, limitSections: 3 });
check("display limits cap arrays without changing reported totals", limited.commands.length === 2 && limited.sections.length === 3 && limited.totalCommands === 7 && limited.totalSections === 11);

const chineseTerms = engine.highlightTerms("启动模板");
check("highlight terms include original Chinese and expanded template keyword", chineseTerms.includes("启动模板") && chineseTerms.includes("template") && chineseTerms.includes("模板"), chineseTerms.join(","));
check("question words do not become highlight noise", !engine.highlightTerms("怎么查主机").includes("怎么"));

const highlighted = engine.highlightHtml("cps template-list", "template");
check("highlightHtml wraps the matching word", highlighted === 'cps <mark class="kw">template</mark>-list', highlighted);
check("highlightHtml escapes HTML from content", engine.highlightHtml("<img src=x onerror=alert(1)>", "template") === "&lt;img src=x onerror=alert(1)&gt;");
check("highlightHtml safely escapes a query containing regex characters", engine.highlightHtml("a.b <tag>", "a.b").includes("&lt;tag&gt;") && engine.highlightHtml("a.b", "a.b").startsWith('<mark class="kw">a.b</mark>'));

const longText = "前".repeat(80) + " 关键字middle " + "后".repeat(80);
const snippet = engine.makeSnippet(longText, "关键字", 12);
check("makeSnippet centers a long document around the matched phrase", snippet.includes("关键字middle") && snippet.startsWith("…") && snippet.endsWith("…"), snippet);

console.log(`\nOK: ${passed} search-engine checks passed`);
