// Tests of site/js/uk.js: node --test "tests/js/*.test.mjs"
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  UK_ENDINGS,
  alternationKey,
  isInfinitive,
  isVerbForm,
  UK_LEMMAS,
  lemmas,
  numberVariants,
  stemRelation,
  ukKey,
  ukStem,
  withoutPrefix,
  wordFuzzyLimit,
} from "../../site/js/uk.js";

test("Ukrainian keys drop every kind of apostrophe", () => {
  for (const word of ["пам'ять", "пам’ять", "памʼять", "память"]) {
    assert.equal(ukKey(word), "память", word);
  }
  assert.deepEqual(numberVariants("п’ять"), ["5"]);
  assert.deepEqual(numberVariants("пять"), ["5"]);
});

test("the whole-word edit distance grows with the query length", () => {
  const limits = [1, 2, 3, 4, 5, 6, 7, 9].map(wordFuzzyLimit);
  assert.deepEqual(limits, [0, 0, 0, 1, 1, 1, 2, 2]);
});

test("endings are tried longest first", () => {
  for (let k = 1; k < UK_ENDINGS.length; k++) {
    assert.ok(UK_ENDINGS[k - 1].length >= UK_ENDINGS[k].length, UK_ENDINGS[k]);
  }
  assert.equal(new Set(UK_ENDINGS).size, UK_ENDINGS.length);
});

test("ukStem cuts noun, adjective and verb endings, keeping two letters", () => {
  const cases = {
    людина: "людин",
    бачити: "бач",
    бачу: "бач",
    бачиш: "бач",
    бачимо: "бач",
    бачать: "бач",
    говорить: "говор",
    говорити: "говор",
    новим: "нов",
    новий: "нов",
    сумуються: "сум", // ся, then the ending
    спілкується: "спілк",
    бачив: "бач",
    лежала: "леж",
    плануй: "план",
    забуваю: "заб",
    стільцем: "стільц",
    стілець: "стілец",
    стільця: "стільц",
    вечора: "вечор",
    їсти: "їс",
    людьми: "люд",
    читаю: "чит",
    читати: "чит",
    мама: "мам",
  };
  for (const [word, stem] of Object.entries(cases)) assert.equal(ukStem(word), stem, word);
});

test("words of up to three letters are not cut", () => {
  for (const word of ["та", "сто", "ніч", "час", "йти"]) assert.equal(ukStem(word), word);
});

test("stemRelation: equal, a long shared start, one letter off", () => {
  assert.equal(stemRelation("бач", "бач"), "equal");
  assert.equal(stemRelation("ма", "ма"), null); // `мати` is not `мало`
  assert.equal(stemRelation("стіл", "стілец"), "prefix");
  assert.equal(stemRelation("люд", "людин"), null); // too short for a shared start
  assert.equal(stemRelation("про", "простий"), null);
  assert.equal(stemRelation("вечор", "вечір"), "alternate"); // before near
  assert.equal(stemRelation("вітр", "вітер"), "near");
  assert.equal(stemRelation("стільц", "стілец"), "near");
  assert.equal(stemRelation("друз", "друг"), "near");
  assert.equal(stemRelation("ноч", "ніч"), "alternate");
  assert.equal(stemRelation("сонй", "сонн"), "near");
  assert.equal(stemRelation("вечор", "вітер"), null);
});

test("irregular forms map to dictionary forms; a Map, not an object", () => {
  assert.deepEqual(lemmas("мене"), ["я"]);
  assert.deepEqual(lemmas("ночі"), []); // alternationKey reaches it
  assert.deepEqual(lemmas("року"), []);
  assert.deepEqual(lemmas("ніччю"), ["ніч"]);
  assert.deepEqual(lemmas("п'ю"), ["пити"]);
  assert.deepEqual(lemmas("пю"), ["пити"]);
  assert.deepEqual(lemmas("п’ю"), ["пити"]);
  assert.deepEqual([...lemmas("їм")].sort(), ["вони", "їсти"]);
  assert.deepEqual(lemmas("друзів"), ["друг"]);
  assert.deepEqual(lemmas("бачу"), []);
  for (const key of ["constructor", "__proto__", "toString"]) assert.deepEqual(lemmas(key), []);
  assert.ok(UK_LEMMAS instanceof Map);
});

test("lemmas by rule: -авати and the future in -тиму", () => {
  /** @type {[string, string[]][]} */
  const cases = [
    ["стаю", ["ставати"]],
    ["даєш", ["давати"]],
    ["пізнаю", ["пізнавати"]],
    ["дізнаюся", ["дізнаватися"]],
    ["продають", ["продавати"]],
    ["знаю", ["знати"]], // not «знавати»
    ["складаю", []], // «складати»: да is no root here
    ["листаю", []],
    ["бачитиму", ["бачити"]],
    ["сміятимуться", ["сміятися"]],
  ];
  for (const [form, expected] of cases) assert.deepEqual(lemmas(form), expected, form);
});

test("verb prefixes, verb endings, infinitives", () => {
  assert.deepEqual(withoutPrefix("побачити"), ["бачити"]);
  assert.deepEqual(withoutPrefix("з'їсти"), ["їсти"]);
  assert.deepEqual(withoutPrefix("підійти").sort(), ["йти", "ійти"].sort());
  assert.deepEqual(withoutPrefix("бачити"), []);
  assert.deepEqual(withoutPrefix("перемога"), []); // no verb form
  assert.deepEqual(withoutPrefix("під"), []); // nothing is left
  for (const word of ["жартую", "бачила", "сміється"]) assert.ok(isVerbForm(word), word);
  for (const word of ["жарт", "друзів", "бачу"]) assert.ok(!isVerbForm(word), word);
  for (const word of ["бачити", "сміятися", "йти"]) assert.ok(isInfinitive(word), word);
  for (const word of ["бачу", "мета", "ти"]) assert.ok(!isInfinitive(word), word);
});

test("number words and digits", () => {
  assert.deepEqual(numberVariants("п'ять"), ["5"]);
  assert.deepEqual(numberVariants("десять"), ["10"]);
  assert.deepEqual(numberVariants("тисяча"), ["1000"]);
  assert.deepEqual(numberVariants("5"), ["пять"]); // a key, without the apostrophe
  assert.deepEqual(numberVariants("1"), ["один", "одна", "одне"]);
  assert.deepEqual(numberVariants("11"), []);
  assert.deepEqual(numberVariants("кіт"), []);
});

test("alternationKey undoes о/е ~ і in a closed syllable", () => {
  /** @type {[string, string, string][]} Two stems and their shared key. */
  const pairs = [
    ["кольор", "колір", "колор"],
    ["ноч", "ніч", "ноч"],
    ["вечор", "вечір", "вечор"],
    ["рок", "рік", "рок"],
    ["кон", "кін", "кон"],
  ];
  for (const [a, b, key] of pairs) {
    assert.equal(alternationKey(a), key, a);
    assert.equal(alternationKey(b), key, b);
    assert.equal(stemRelation(a, b), "alternate", `${a} ~ ${b}`);
  }
  assert.equal(stemRelation("ді", "до"), null); // stems of three letters or more
  assert.equal(stemRelation("про", "прі"), "alternate");
  assert.equal(stemRelation("про", "пра"), null);
  assert.equal(stemRelation("бач", "біч"), null); // only о (or ьо) and і alternate
});
