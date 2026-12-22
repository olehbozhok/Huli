// Tests of site/js/route.js: node --test "tests/js/*.test.mjs"
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  decode,
  formatHash,
  isHttps,
  parseHash,
  sectionHref,
  sourceHref,
  wordHref,
} from "../../site/js/route.js";

test("parseHash reads the three routes, with or without #", () => {
  assert.deepEqual(parseHash("#q=mi%20vidi"), { kind: "query", query: "mi vidi" });
  assert.deepEqual(parseHash("w=-tai"), { kind: "word", form: "-tai" });
  assert.deepEqual(parseHash("#s=11c"), { kind: "section", id: "11c" });
  assert.deepEqual(parseHash("#q=a=b"), { kind: "query", query: "a=b" });
});

test("parseHash falls back to home on empty, unknown or blank hashes", () => {
  for (const hash of ["", "#", "#q=", "#q=%20", "#x=1", "#vidi"]) {
    assert.deepEqual(parseHash(hash), { kind: "home" }, hash);
  }
});

test("a malformed percent sequence does not throw", () => {
  assert.equal(decode("%E0%A4%A"), "%E0%A4%A");
  assert.equal(decode("100%"), "100%");
  assert.deepEqual(parseHash("#q=100%"), { kind: "query", query: "100%" });
  assert.deepEqual(parseHash("#w=%D0"), { kind: "word", form: "%D0" });
});

test("formatHash round-trips through parseHash", () => {
  const routes = /** @type {const} */ ([
    { kind: "query", query: "бачу #1 & 50%" },
    { kind: "word", form: "lu doke" },
    { kind: "word", form: "mi'a" },
    { kind: "section", id: "11c" },
  ]);
  for (const route of routes) assert.deepEqual(parseHash(formatHash(route)), route);
  assert.equal(formatHash({ kind: "home" }), "");
  assert.equal(wordHref("lu doke"), "#w=lu%20doke");
  assert.equal(sectionHref("11c"), "#s=11c");
});

test("sourceHref points at a heading of the rendered reference, encoded", () => {
  const source = "https://github.com/o/r/blob/main/";
  const href = sourceHref(source, "11a-словотвір-річ--kano", "rules");
  assert.match(href, /^[\x21-\x7e]+$/);
  assert.equal(decodeURI(href), `${source}consolidated_rules.md#11a-словотвір-річ--kano`);
  assert.equal(sourceHref(source, "p-1", "pronunciation"), `${source}pronunciation.md#p-1`);
});

test("isHttps accepts only absolute https addresses", () => {
  assert.equal(isHttps("https://github.com/o/r/blob/x/a.md#3"), true);
  for (const url of ["http://github.com/", "javascript:alert(1)", "//evil", "a.md", "", "https:"]) {
    assert.equal(isHttps(url), false, url);
  }
});
