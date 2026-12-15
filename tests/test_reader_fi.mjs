// The website's reader on the same current / non-current document as tests/test_reader_fi.py.
// Run from the repo root: node tests/test_reader_fi.mjs
import { parseIxbrl, balanceSheetFrom } from "../worker/worker.js";
import fs from "fs";
const want = JSON.parse(fs.readFileSync(new URL("./fixtures/eos_fi_expected.json", import.meta.url)));
const bs = balanceSheetFrom(parseIxbrl(fs.readFileSync(new URL("./fixtures/eos_fi_doc.xhtml", import.meta.url), "utf8")), "2026-03-31");
const map = { cl: "credShort", cd: "credLong" }, got = Object.fromEntries(Object.keys(want).map(k => [k, bs ? bs[map[k] || k] : null]));
console.log(JSON.stringify(got));
const ok = bs && Object.entries(want).every(([k, v]) => got[k] !== null && got[k] !== undefined && Math.abs(got[k] - v) <= 1) && bs.balanced && bs.balancedAsRead;
console.log(ok ? "PASS" : "FAIL"); process.exit(ok ? 0 : 1);
