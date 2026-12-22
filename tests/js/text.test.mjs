// Tests of site/js/text.js: node --test "tests/js/*.test.mjs"
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  clauses,
  fromLookalikes,
  isCyrillic,
  isDigits,
  normalize,
  osaDistance,
  readingParts,
  splitWords,
  tokenize,
} from "../../site/js/text.js";

test("normalize trims, lowercases, composes and unifies apostrophes", () => {
  assert.equal(normalize("  DubaTai \n"), "dubatai");
  assert.equal(normalize("ім’я"), "ім'я");
  assert.equal(normalize("імʼя"), "ім'я");
  assert.equal(normalize("и\u0306"), "й");
});

test("normalize strips diacritics from Latin letters only", () => {
  assert.equal(normalize("dúbàtâï"), "dubatai");
  assert.equal(normalize("Ĥuli"), "huli");
  assert.equal(normalize("їжак й"), "їжак й");
  assert.equal(normalize("і\u0308"), "ї");
});

test("tokenize keeps letters, digits and inner apostrophes", () => {
  const tokens = tokenize("«Huli, tu naro voo?» (1900)");
  assert.deepEqual(tokens, ["huli", "tu", "naro", "voo", "1900"]);
  assert.deepEqual(tokenize("ім’я 'mi' — ''"), ["ім'я", "mi"]);
  assert.deepEqual(tokenize("   "), []);
  assert.deepEqual(tokenize("?!—"), []);
});

test("isCyrillic and isDigits", () => {
  assert.equal(isCyrillic("mi"), false);
  assert.equal(isCyrillic("mi я"), true);
  assert.equal(isDigits("1000"), true);
  assert.equal(isDigits("11f"), false);
});

test("clauses split at punctuation and drop empty ones", () => {
  assert.deepEqual(clauses("Mi lu, doke tu."), [
    ["mi", "lu"],
    ["doke", "tu"],
  ]);
  assert.deepEqual(clauses("mi — «lu doke»?!"), [["mi"], ["lu", "doke"]]);
  assert.deepEqual(clauses("ім’я; ok"), [["ім'я"], ["ok"]]);
  assert.deepEqual(clauses(" ,. "), []);
});

test("fromLookalikes reads Cyrillic look-alikes in a Latin word as Latin", () => {
  assert.equal(fromLookalikes("vіdі"), "vidi"); // і is Cyrillic
  assert.equal(fromLookalikes("stulkаnо"), "stulkano");
  assert.equal(fromLookalikes("vidi"), "vidi");
  assert.equal(fromLookalikes("сік"), "сік"); // only Cyrillic: a Ukrainian word
  assert.equal(fromLookalikes("viдi"), "viдi"); // д looks like no Latin letter
});

test("osaDistance counts a swap of neighbours as one edit", () => {
  assert.equal(osaDistance("vidi", "vidi"), 0);
  assert.equal(osaDistance("vidi", "vdii"), 1);
  assert.equal(osaDistance("vidi", "vid"), 1);
  assert.equal(osaDistance("kitten", "sitting"), 3);
  assert.equal(osaDistance("ca", "abc"), 3); // OSA, not unrestricted Damerau
  assert.equal(osaDistance("", "abc"), 3);
});

test("osaDistance stops at the limit", () => {
  assert.equal(osaDistance("dubataipin", "mi", 2), 3);
  assert.equal(osaDistance("abcdef", "uvwxyz", 1), 2);
  assert.equal(osaDistance("stulkano", "stulkana", 1), 1);
});

/** @param {string} text */
const words = (text) => splitWords(text).filter((p) => p.token !== null);

test("splitWords keeps the text as written, words with their tokens", () => {
  const text = "Mi vidi, vidita VIDI.";
  const pieces = splitWords(text);
  assert.deepEqual(pieces, [
    { text: "Mi", token: "mi" },
    { text: " ", token: null },
    { text: "vidi", token: "vidi" },
    { text: ", ", token: null },
    { text: "vidita", token: "vidita" },
    { text: " ", token: null },
    { text: "VIDI", token: "vidi" },
    { text: ".", token: null },
  ]);
  assert.equal(pieces.map((p) => p.text).join(""), text);
});

test("splitWords: gaps at the ends, punctuation runs and empty text", () => {
  assert.deepEqual(splitWords("«Huli?» — 5!"), [
    { text: "«", token: null },
    { text: "Huli", token: "huli" },
    { text: "?» — ", token: null },
    { text: "5", token: "5" },
    { text: "!", token: null },
  ]);
  assert.deepEqual(splitWords(""), []);
  assert.deepEqual(splitWords(" , "), [{ text: " , ", token: null }]);
});

test("splitWords: inner apostrophes stay in the word, outer ones go to the gaps", () => {
  assert.deepEqual(words("mi\u2019a tu"), [
    { text: "mi\u2019a", token: "mi'a" },
    { text: "tu", token: "tu" },
  ]);
  const text = "'mi' ''";
  assert.deepEqual(splitWords(text), [
    { text: "'", token: null },
    { text: "mi", token: "mi" },
    { text: "' ''", token: null },
  ]);
});

test("splitWords: diacritics stay in the text, not in the token", () => {
  const text = "Dúbatai e\u0301";
  assert.deepEqual(words(text), [
    { text: "Dúbatai", token: "dubatai" },
    { text: "e\u0301", token: "e" },
  ]);
  assert.equal(
    splitWords(text)
      .map((p) => p.text)
      .join(""),
    text,
  );
});

test("splitWords gives the tokens of tokenize", () => {
  const text = "«Huli, tu naro voo?» (1900) ім’я 'mi' — ''";
  assert.deepEqual(
    words(text).map((p) => p.token),
    tokenize(text),
  );
});

test("readingParts marks the stressed vowels in the word as it is spelled", () => {
  assert.deepEqual(readingParts("dubatAi", "dubatai"), [
    { text: "dubat", marked: false },
    { text: "a", marked: true },
    { text: "i", marked: false },
  ]);
  assert.deepEqual(readingParts("Aau", "aau"), [
    { text: "a", marked: true },
    { text: "au", marked: false },
  ]);
  assert.deepEqual(readingParts("vidi", "vidi"), [{ text: "vidi", marked: false }]);
  // the capital of a name is not a stress
  assert.deepEqual(readingParts("ukraIna", "Ukraina"), [
    { text: "Ukra", marked: false },
    { text: "i", marked: true },
    { text: "na", marked: false },
  ]);
});
