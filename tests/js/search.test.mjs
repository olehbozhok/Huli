// Tests of site/js/search.js on a small fixture: node --test "tests/js/*.test.mjs"
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  BOUNDS,
  FAMILY_DEPTH,
  buildIndex,
  cardNotes,
  compounds,
  counts,
  decompose,
  derivedFrom,
  endingOf,
  family,
  gloss,
  mentionsOf,
  nearDecompose,
  phrasesWith,
  search,
  sectionNav,
  groupSections,
  homeModel,
  sentencesWith,
  sentencesWithAll,
  similarLimit,
  spellingOf,
  splitNotes,
  suffixOf,
  suffixWords,
} from "../../site/js/search.js";

/**
 * @param {string} form
 * @param {string | string[]} meanings
 * @param {string[] | null} [from]
 */
function word(form, meanings, from = null) {
  const list = Array.isArray(meanings) ? meanings : [meanings];
  return {
    form,
    spelling: form,
    stress: null,
    reading: null,
    ipa: null,
    from,
    meanings: list.map((text) => ({
      uk: [{ t: text }],
      short: text.split(/;| \(| — /)[0],
      place: "8",
      section: "8",
      theme: null,
      note: null,
      nosuf: [],
    })),
  };
}

/**
 * @param {string} huli
 * @param {string} uk
 */
function sentence(huli, uk) {
  return { huli, uk, section: "16", line: 1, kind: "example" };
}

const DATA = {
  schema: 1,
  revision: "r",
  source: "s/",
  words: [
    word("mi", "я"),
    word("tu", "ти"),
    word("lu", "майбутнє"),
    word("doke", "дякувати"),
    word("lu doke", "будь ласка (у проханні)"),
    word("ta", "так"),
    word("ta doke", "будь ласка (у відповідь на подяку)"),
    word("vidi", "бачити"),
    word("duba", "лежати"),
    word("dubatai", "сонний", ["duba", "-tai"]),
    word("stul", "сидіти"),
    word("stulkano", "стілець (те, на що можна сісти)", ["stul", "-kano"]),
    word("stulkana", "анус"),
    word("lin", ["людина", "людина взагалі"]),
    word("hou", "новий"),
    word("hou aro boma", "з Новим роком"),
    word("unu", "1"),
    word("du", "2"),
    word("dek", "10"),
    word("pangopin", "план (розділ 11f)"),
    word("mi'a", "тест апострофа"),
    word("vekto", "вечір"),
    word("tempo", "час (загалом)"),
    word("pre", "(скільки часу) тому; без числа — попередня одиниця часу"),
    word("kon", "разом з кимось"),
    word("mnemo", ["пам'ятати", "пам'ять"]),
    word("huli", "привіт"),
  ],
  suffixes: [
    { form: "-kano", section: "11a", group: "Річ" },
    { form: "-pin", section: "11f", group: "Річ" },
    { form: "-tai", section: "11c", group: "Стан" },
  ],
  endings: [{ form: "-a", section: "10a" }],
  themes: [],
  unthemed: [],
  sections: [],
  sentences: [
    sentence("Mi vidi tu", "Я бачу тебе."),
    sentence("Tu vidi mi, lu doke", "Ти бачиш мене, будь ласка."),
    sentence("Mi naro dubatai", "Мені хочеться спати."),
    sentence("Mi vidi stulkano", "Я бачу стілець."),
    sentence("Mi vidi unu", "1"),
    sentence("Mi vidi dek", "2"),
    sentence("Mi vidi lin", "3"),
    sentence("Mi vidi hou", "4"),
    sentence("Mi vidi tu", "Я бачу тебе (ще раз)."),
  ],
  mentions: { vidi: ["8"] },
};

const index = buildIndex(DATA);

/**
 * @param {import('../../site/js/types.js').SearchResult} result
 * @param {string} id
 */
function layerOf(result, id) {
  return result.layers.find((l) => l.id === id);
}

/**
 * @param {import('../../site/js/types.js').SearchResult} result
 * @param {string} id
 */
function forms(result, id) {
  const layer = layerOf(result, id);
  return layer ? layer.hits.map((h) => ("form" in h ? h.form : "")) : [];
}

/** @param {import('../../site/js/types.js').SearchResult} result */
function ids(result) {
  return result.layers.map((l) => l.id);
}

// --- Index ---

test("notes in parentheses are split off; section references are dropped", () => {
  assert.deepEqual(splitNotes("план (розділ 11f)"), { main: "план  ", notes: "" });
  assert.deepEqual(splitNotes("час (загалом)").notes.trim(), "загалом");
  assert.deepEqual(splitNotes("a (див. розділи 3, 9a) b").notes, "");
  assert.equal(splitNotes("a (b (c) d) e").notes.replace(/\s+/g, " ").trim(), "b c d");
  assert.equal(splitNotes("a (b").notes.trim(), "b"); // not closed
  assert.equal(splitNotes("a) b").main, "a) b");
});

test("the index keeps the first of sentences with the same Huli text", () => {
  assert.deepEqual(
    sentencesWith(index, "vidi tu").map((h) => h.sentence.uk),
    ["Я бачу тебе."],
  );
});

// --- Huli words ---

test("an empty or punctuation-only query gives an empty result", () => {
  for (const query of ["", "   ", "?!", "«»", "-"]) {
    const result = search(index, query);
    assert.equal(result.mode, "empty");
    assert.deepEqual(result.layers, []);
  }
});

test("exact match ignores case, spaces, diacritics and punctuation", () => {
  for (const query of ["vidi", " VIDI ", "vídi", "vidi?"]) {
    const result = search(index, query);
    assert.equal(result.mode, "word");
    assert.deepEqual(layerOf(result, "exact")?.hits, [{ form: "vidi", shorts: ["бачити"] }]);
  }
});

test("Cyrillic look-alikes inside a Latin word are read as Latin", () => {
  const result = search(index, "vіdі"); // Cyrillic і
  assert.equal(result.mode, "word");
  assert.deepEqual(result.terms, ["vidi"]);
  assert.deepEqual(forms(result, "exact"), ["vidi"]);
  assert.equal(search(index, "сік").mode, "meaning"); // all Cyrillic: Ukrainian
});

test("apostrophe variants find the same form", () => {
  for (const query of ["mi'a", "mi’a", "miʼa"]) {
    assert.deepEqual(forms(search(index, query), "exact"), ["mi'a"]);
  }
});

test("shorts are unique per form", () => {
  assert.deepEqual(layerOf(search(index, "lin"), "exact")?.hits[0], {
    form: "lin",
    shorts: ["людина", "людина взагалі"],
  });
});

test("a known suffix with its dash is a suffix hit", () => {
  const result = search(index, "-tai");
  assert.equal(result.mode, "word");
  assert.deepEqual(ids(result), ["suffix"]);
  assert.deepEqual(layerOf(result, "suffix")?.hits, [{ form: "-tai", shorts: [] }]);
  const titled = buildIndex({
    ...DATA,
    sections: [{ id: "11c", title: "Словотвір, стан: -tai", line: 3 }],
  });
  assert.deepEqual(layerOf(search(titled, "-tai"), "suffix")?.hits[0].shorts, [
    "Словотвір, стан: -tai",
  ]);
  assert.deepEqual(ids(search(index, "-vidi")), ["exact", "sentences"]); // not a suffix
});

test("decomposition goes to the deepest known base and flags known steps", () => {
  const result = decompose(index, "dubataipin");
  assert.deepEqual(result, {
    base: { form: "duba", shorts: ["лежати"] },
    suffixes: ["-tai", "-pin"],
    steps: [
      { form: "dubatai", known: true, shorts: ["сонний"] },
      { form: "dubataipin", known: false, shorts: [] },
    ],
    alsoReads: false,
  });
  assert.deepEqual(ids(search(index, "dubataipin")), ["decomposition"]);
});

test("a known word is also read as its decomposition", () => {
  const result = search(index, "stulkano");
  assert.deepEqual(forms(result, "exact"), ["stulkano"]);
  const layer = layerOf(result, "decomposition");
  assert.equal(layer?.id, "decomposition");
  if (layer?.id === "decomposition") {
    assert.equal(layer.hits[0].alsoReads, true);
    assert.equal(layer.hits[0].base.form, "stul");
  }
});

test("an unknown suffix chain or base gives no decomposition", () => {
  assert.equal(decompose(index, "xyzpin"), null);
  assert.equal(decompose(index, "dubaxyz"), null);
  assert.equal(decompose(index, "pin"), null);
  assert.equal(decompose(index, "unua")?.base.form, "unu");
});

test("an ending is peeled only as the last part of the word", () => {
  assert.deepEqual(decompose(index, "kvina"), null); // kvin is not in the fixture
  assert.deepEqual(decompose(index, "dua")?.suffixes, ["-a"]);
  assert.deepEqual(decompose(index, "dubataia")?.suffixes, ["-tai", "-a"]);
  assert.equal(decompose(index, "unuaa"), null);
  assert.equal(decompose(index, "unuapin"), null);
  assert.equal(nearDecompose(index, "unuapinn"), null, "no suffix after an ending");
  assert.deepEqual(endingOf(index, "-A"), { form: "-a", section: "10a" });
  assert.equal(endingOf(index, "-pin"), null);
  assert.equal(suffixOf(index, "-a"), null);
});

test("peeling stops after BOUNDS.suffixes suffixes", () => {
  const many = "duba" + "pin".repeat(BOUNDS.suffixes);
  assert.equal(decompose(index, many)?.suffixes.length, BOUNDS.suffixes);
  assert.equal(decompose(index, many + "pin"), null);
  const begin = performance.now();
  search(index, "a".repeat(5000));
  search(index, "dubatai".repeat(200));
  search(index, Array.from({ length: 500 }, () => "vidi").join(" "));
  assert.ok(performance.now() - begin < 1000);
});

test("a word made of known forms is read as a compound", () => {
  assert.deepEqual(
    compounds(index, "dudek").map((c) => c.parts.map((p) => p.form)),
    [["du", "dek"]],
  );
  assert.deepEqual(
    compounds(index, "unududek").map((c) => c.parts.map((p) => p.form)),
    [["unu", "du", "dek"]],
  );
  assert.deepEqual(compounds(index, "dekx"), []); // a part of one letter is not a form
  const result = search(index, "dudek");
  assert.deepEqual(ids(result), ["compound", "similar"]);
  assert.deepEqual(ids(search(index, "vidi")).includes("compound"), false);
});

test("a misspelt derived word is read near its decomposition", () => {
  const near = nearDecompose(index, "dubatapin"); // dubata + -pin, dubata ~ dubatai
  assert.equal(near?.base.form, "dubatai");
  assert.deepEqual(near?.suffixes, ["-pin"]);
  assert.equal(near?.steps.at(-1)?.form, "dubataipin");
  const tail = nearDecompose(index, "dubataipinn"); // -pinn ~ -pin
  assert.equal(tail?.base.form, "dubatai");
  assert.deepEqual(tail?.suffixes, ["-pin"]);
  assert.equal(nearDecompose(index, "xyzxyzpin"), null);
  assert.deepEqual(ids(search(index, "dubataipinn")), ["near"]);
});

test("similar forms follow the length thresholds", () => {
  assert.equal(similarLimit(2), -1);
  assert.equal(similarLimit(3), 1);
  assert.equal(similarLimit(4), 1);
  assert.equal(similarLimit(5), 2);
  assert.deepEqual(forms(search(index, "mu"), "similar"), []);
  assert.deepEqual(forms(search(index, "vid"), "similar"), ["vidi"]);
  assert.deepEqual(forms(search(index, "stulkanu"), "similar"), ["stulkana", "stulkano"]);
  const exact = search(index, "stulkano");
  assert.deepEqual(forms(exact, "similar"), ["stulkana"]);
});

test("prefix layer lists other forms that start with the query", () => {
  const result = search(index, "st");
  assert.deepEqual(forms(result, "prefix"), ["stul", "stulkana", "stulkano"]);
  const hou = search(index, "hou");
  assert.deepEqual(forms(hou, "prefix"), ["hou aro boma"]);
  assert.deepEqual(forms(search(index, "vid"), "prefix"), []); // already similar
});

test("a layer has all its hits and shows the first few", () => {
  const result = search(index, "vidi");
  const layer = layerOf(result, "sentences");
  assert.equal(layer?.hits.length, 7);
  assert.equal(layer?.shown, 5);
  assert.deepEqual(layerOf(search(index, "vid"), "sentences"), undefined);
});

// --- Glosser ---

test("the glosser finds fixed phrases first and offers their words", () => {
  const rows = gloss(index, [["tu", "vidi", "mi", "lu", "doke"]]);
  assert.deepEqual(
    rows.map((g) => [g.text, g.form, g.match]),
    [
      ["tu", "tu", "exact"],
      ["vidi", "vidi", "exact"],
      ["mi", "mi", "exact"],
      ["lu doke", "lu doke", "phrase"],
    ],
  );
  assert.deepEqual(
    rows[3].alternative.map((g) => [g.form, g.match]),
    [
      ["lu", "exact"],
      ["doke", "exact"],
    ],
  );
  assert.deepEqual(rows[0].alternative, []);
});

test("a phrase never spans punctuation", () => {
  const rows = search(index, "mi lu, doke tu").gloss;
  assert.deepEqual(
    rows.map((g) => g.form),
    ["mi", "lu", "doke", "tu"],
  );
  assert.deepEqual(
    search(index, "mi ta doke tu").gloss.map((g) => g.form),
    ["mi", "ta doke", "tu"],
  );
});

test("the glosser decomposes from the deepest known step, guesses and admits gaps", () => {
  const rows = search(index, "Mi dubataipin vidii dudek dubatapin xyz!").gloss;
  assert.deepEqual(
    rows.map((g) => [g.text, g.form, g.match, g.shorts, g.suffixes]),
    [
      ["mi", "mi", "exact", ["я"], []],
      ["dubataipin", "dubatai", "decomposition", ["сонний"], ["-pin"]],
      ["vidii", "vidi", "similar", ["бачити"], []],
      ["dudek", null, "compound", [], []],
      ["dubatapin", "dubatai", "near", ["сонний"], ["-pin"]],
      ["xyz", null, "none", [], []],
    ],
  );
  assert.deepEqual(
    rows[3].parts.map((p) => p.form),
    ["du", "dek"],
  );
  assert.deepEqual(search(index, "mi unua").gloss[1], {
    text: "unua",
    form: "unu",
    match: "decomposition",
    shorts: ["1"],
    suffixes: ["-a"],
    parts: [],
    alternative: [],
  });
});

test("the glosser lists sentences with all the words, those in order first", () => {
  const result = search(index, "mi tu vidi");
  assert.equal(result.mode, "gloss");
  assert.deepEqual(
    layerOf(result, "sentences")?.hits.map((h) => ("sentence" in h ? h.sentence.huli : "")),
    ["Mi vidi tu", "Tu vidi mi, lu doke"],
  );
  assert.deepEqual(
    sentencesWithAll(index, ["tu", "vidi"]).map((h) => h.sentence.huli),
    ["Tu vidi mi, lu doke", "Mi vidi tu"],
  );
});

// --- Ukrainian ---

test("Ukrainian: whole meaning; the word or its stem; a related stem; a prefix", () => {
  assert.deepEqual(forms(search(index, "сонний"), "uk-meaning"), ["dubatai"]);
  assert.deepEqual(forms(search(index, "Новим"), "uk-meaning"), ["hou"]);
  assert.deepEqual(forms(search(index, "Новим"), "uk-word"), ["hou aro boma"]);
  assert.deepEqual(forms(search(index, "бачу"), "uk-meaning"), ["vidi"]);
  assert.deepEqual(forms(search(index, "бачиш"), "uk-meaning"), ["vidi"]);
  assert.deepEqual(forms(search(index, "стіл"), "uk-stem"), ["stulkano"]);
  assert.deepEqual(forms(search(index, "сті"), "uk-prefix"), ["stulkano"]);
  assert.deepEqual(ids(search(index, "ст")), []); // too short to be a prefix
});

test("Ukrainian: within a layer a base comes before the words made from it", () => {
  // iritai has the shorter meaning, but iri is its base: fewer derivation steps first
  const local = buildIndex({
    ...DATA,
    words: [
      word("iritaista", "дедалі більше хочеться йти", ["iritai", "-sta"]),
      word("iritai", "хочеться йти", ["iri", "-tai"]),
      word("iri", "йти; про час — рухатися, наближатися"),
    ],
  });
  assert.deepEqual(local.depth.get("iri"), 0);
  assert.deepEqual(local.depth.get("iritai"), 1);
  assert.deepEqual(local.depth.get("iritaista"), 2);
  assert.deepEqual(forms(search(local, "йду"), "uk-word"), ["iri", "iritai", "iritaista"]);
});

test("a fixed phrase is one derivation step above its deepest word", () => {
  // the phrase has the shorter meaning, but it is made of iri
  const local = buildIndex({
    ...DATA,
    words: [
      word("iri tovo", "йти"),
      word("iri", "йти; про час — рухатися, наближатися"),
      word("iritai", "хочеться йти", ["iri", "-tai"]),
      word("iritai tovo", "хочеться йти до"),
      word("xyz tovo", "щось"),
    ],
  });
  assert.equal(local.depth.get("iri tovo"), 1); // tovo is not in the dictionary: 0
  assert.equal(local.depth.get("iritai tovo"), 2);
  assert.equal(local.depth.get("xyz tovo"), 1);
});

test("a cycle in from does not hang the index", () => {
  const local = buildIndex({
    ...DATA,
    words: [word("aba", "а", ["abatai", "-pin"]), word("abatai", "б", ["aba", "-tai"])],
  });
  assert.ok(Number.isFinite(local.depth.get("aba")));
  assert.ok(Number.isFinite(local.depth.get("abatai")));
});

test("Ukrainian: a stem one letter off is a fuzzy match", () => {
  assert.deepEqual(ids(search(index, "стільця")), ["uk-fuzzy"]);
  assert.deepEqual(forms(search(index, "стільця"), "uk-fuzzy"), ["stulkano"]);
  assert.deepEqual(forms(search(index, "сонйи"), "uk-fuzzy"), ["dubatai"]); // a typo
});

test("Ukrainian: apostrophes do not matter", () => {
  // памяті has the stem of the one-word meaning памятати
  for (const query of [
    "память",
    "пам'ять",
    "пам’ять",
    "памʼять",
    "пам'ятати",
    "памятати",
    "памяті",
  ]) {
    assert.deepEqual(forms(search(index, query), "uk-meaning"), ["mnemo"], query);
  }
});

test("Ukrainian: a whole word with a typo is a fuzzy match", () => {
  for (const query of ["пямять", "памьять", "привт", "людниа"]) {
    assert.ok(forms(search(index, query), "uk-fuzzy").length > 0, query);
  }
  assert.deepEqual(forms(search(index, "пямять"), "uk-fuzzy"), ["mnemo"]);
  assert.deepEqual(forms(search(index, "привт"), "uk-fuzzy"), ["huli"]);
  assert.deepEqual(forms(search(index, "людниа"), "uk-fuzzy"), ["lin"]);
  // under four letters no typo is allowed; seven letters allow two
  assert.deepEqual(ids(search(index, "тк")), []);
  assert.deepEqual(forms(search(index, "сидітии"), "uk-fuzzy"), ["stul"]);
  assert.deepEqual(ids(search(index, "сдітии")), []); // six letters allow one
  assert.deepEqual(forms(search(index, "стлецьь"), "uk-fuzzy"), ["stulkano"]);
});

test("Ukrainian: fewer edits rank first, then shorter meanings", () => {
  const ranked = buildIndex({
    ...DATA,
    words: [word("s", "сидітіі"), word("r", "сидіти і стояти"), word("p", "сидіти довго")],
  });
  // one edit before two, then the shorter meaning
  assert.deepEqual(forms(search(ranked, "сидітии"), "uk-fuzzy"), ["p", "r", "s"]);
});

test("Ukrainian: irregular forms reach their dictionary form", () => {
  // a one-word meaning that is the dictionary form is exact
  assert.deepEqual(forms(search(index, "мене"), "uk-meaning"), ["mi"]);
  assert.deepEqual(forms(search(index, "тобі"), "uk-meaning"), ["tu"]);
  assert.deepEqual(layerOf(search(index, "люди"), "uk-meaning")?.hits, [
    { form: "lin", shorts: ["людина"], meanings: [0] },
  ]);
  // in a longer meaning it ranks as the word
  const kon = buildIndex({ ...DATA, words: [word("lino", "людина взагалі")] });
  assert.deepEqual(forms(search(kon, "людей"), "uk-word"), ["lino"]);
  // another form of the same word in the meaning is related
  const eat = buildIndex({ ...DATA, words: [word("food", "те, що їдять")] });
  for (const query of ["їм", "їсти"]) {
    assert.deepEqual(forms(search(eat, query), "uk-stem"), ["food"], query);
  }
});

test("Ukrainian: a verb prefix is cut off only before an infinitive", () => {
  const local = buildIndex({
    ...DATA,
    words: [
      word("eat", "їсти"),
      word("wish", "хочеться поїсти", ["eat", "-tai"]),
      word("bye", "привіт (до поїсти)"),
      word("sorry", "виїсти"),
      word("hour", "года"),
    ],
  });
  /** @param {string} query */
  const layers = (query) => {
    const result = search(local, query);
    return result.layers.map((l) => [l.id, forms(result, l.id)]);
  };
  assert.deepEqual(layers("поїсти"), [
    ["uk-root", ["eat"]], // the root of wish, which has the verb itself
    ["uk-word", ["wish"]],
    ["uk-note", ["bye"]],
  ]);
  assert.deepEqual(layers("виїсти"), [["uk-meaning", ["sorry"]]]); // a base has the word
  assert.deepEqual(forms(search(local, "погода"), "uk-bare"), []); // a noun
  // with all the words, but one of them only without its prefix
  assert.deepEqual(forms(search(local, "привіт поїсти"), "uk-bare"), ["eat"]);
});

test("Ukrainian: the root a verb leads to comes after the exact meanings", () => {
  const local = buildIndex({
    ...DATA,
    words: [
      word("see", "бачити"),
      word("sorry", "вибачати, x"),
      word("sorrytai", "хочеться пробачити", ["sorry", "-tai"]),
      word("sorrytaipin", "бажання пробачити", ["sorrytai", "-pin"]),
      word("sit", "сидіти"),
      word("sittai", "хочеться сісти", ["sit", "-tai"]),
      word("lie", "лежати"),
      word("lietai", "сонний", ["lie", "-tai"]),
      word("lietaista", "більше хочеться спати", ["lietai", "-sta"]),
      word("good", "добре"),
      word("goodsta", "кращати, x", ["good", "-sta"]),
      word("mean", "залежить, y"),
      word("break", "ламати"),
      word("breakpin", "злам, уламок", ["break", "-pin"]),
    ],
  });
  /** @param {string} query */
  const layers = (query) => {
    const result = search(local, query);
    return result.layers.map((l) => [l.id, forms(result, l.id)]);
  };
  // no word has the verb itself: a whole meaning without the prefix
  assert.deepEqual(layers("розламати"), [["uk-root", ["break"]]]);
  // the derived words name another root than the prefix does
  const other = buildIndex({ ...local.data, words: local.data.words.slice(0, 4) });
  assert.equal(search(other, "пробачать").layers[0].id, "uk-root");
  assert.deepEqual(forms(search(other, "пробачать"), "uk-root"), ["sorry"]);
  assert.ok(!search(other, "пробачать").layers.some((l) => l.id === "uk-bare"));
  // no prefix to cut: the root of the word made right from it
  assert.deepEqual(layers("сісти"), [
    ["uk-root", ["sit"]],
    ["uk-word", ["sittai"]],
  ]);
  assert.deepEqual(layers("спати"), [["uk-word", ["lietaista"]]]); // two steps from lie
  assert.deepEqual(layers("кращати"), [["uk-word", ["goodsta"]]]); // the root is no verb
  // a noun, and a verb some root has itself
  assert.deepEqual(layers("злам")[0], ["uk-word", ["breakpin"]]);
  assert.deepEqual(layers("залежить"), [["uk-word", ["mean"]]]);
});

test("Ukrainian: a verb is not the noun with its stem", () => {
  const local = buildIndex({ ...DATA, words: [word("joke", "жарт"), word("kid", "жартувати, x")] });
  assert.deepEqual(forms(search(local, "жартую"), "uk-meaning"), []);
  assert.deepEqual(forms(search(local, "жартую"), "uk-word"), ["joke", "kid"]);
  assert.deepEqual(forms(search(local, "жарту"), "uk-meaning"), ["joke"]);
});

test("Ukrainian: suffixes come last, or alone", () => {
  const local = buildIndex({
    ...DATA,
    words: [word("-tai", "стан"), word("naro", "мати стан"), word("x", "річ (у стані)")],
  });
  const result = search(local, "стан");
  assert.deepEqual(ids(result), ["uk-word", "uk-note", "uk-suffix"]);
  assert.deepEqual(forms(result, "uk-suffix"), ["-tai"]);
  // a suffix with all the words does not hide the words with some of them
  const alone = buildIndex({ ...DATA, words: [word("-tai", "стан дії")] });
  assert.deepEqual(ids(search(alone, "стан")), ["uk-suffix"]);
});

test("numbers: a compound number names the section, by the part of speech", () => {
  /** @param {string} form @param {string} uk @param {string} section */
  const numeral = (form, uk, section) => {
    const w = word(form, uk);
    return { ...w, meanings: w.meanings.map((m) => ({ ...m, section, pos: "число" })) };
  };
  const local = buildIndex({
    ...DATA,
    words: [numeral("tu", "2", "77"), numeral("ten", "10", "77"), word("kat", "кіт")],
  });
  for (const query of ["tuten", "tu ten", "tuten kat", "ten tua", "20"]) {
    assert.equal(search(local, query).numbers, "77", query);
  }
  for (const query of ["tu", "katten", "tu kat", "10", "кіт"]) {
    assert.equal(search(local, query).numbers, null, query);
  }
  assert.equal(search(index, "dudek").numbers, null); // no word here is marked as a number
});

test("Ukrainian: a one-word meaning that is the query word in another form is exact", () => {
  for (const [query, form] of [
    ["вечора", "vekto"], // alternation
    ["бачу", "vidi"], // equal stem
    ["людей", "lin"], // dictionary form
  ]) {
    assert.deepEqual(forms(search(index, query), "uk-meaning"), [form], query);
  }
  assert.deepEqual(forms(search(index, "сті"), "uk-meaning"), []); // a prefix is not the word
  assert.deepEqual(forms(search(index, "сонйи"), "uk-meaning"), []); // nor a typo
});

test("Ukrainian: an equal stem ranks as the word, shorter meanings first", () => {
  assert.deepEqual(forms(search(index, "часу"), "uk-meaning"), ["tempo"]);
  assert.deepEqual(forms(search(index, "часу"), "uk-word"), ["pre"]);
});

test("Ukrainian: notes rank last, section references are not searched", () => {
  const result = search(index, "сісти");
  assert.deepEqual(ids(result), ["uk-note"]);
  assert.deepEqual(forms(result, "uk-note"), ["stulkano"]);
  assert.deepEqual(ids(search(index, "розділ")), []);
  assert.deepEqual(forms(search(index, "загалом"), "uk-note"), ["tempo"]);
});

test("Ukrainian: a form appears once, in its best layer, with the meanings there", () => {
  const exact = search(index, "людина");
  assert.deepEqual(ids(exact), ["uk-meaning"]);
  assert.deepEqual(layerOf(exact, "uk-meaning")?.hits, [
    { form: "lin", shorts: ["людина"], meanings: [0] },
  ]);
});

test("Ukrainian: meanings with all the words come first; short words alone only then", () => {
  const result = search(index, "з новим роком");
  assert.deepEqual(forms(result, "uk-meaning"), ["hou aro boma"]);
  assert.deepEqual(forms(result, "uk-partial"), ["hou"]);
  assert.deepEqual(forms(search(index, "з"), "uk-word"), ["kon", "hou aro boma"]);
  // «з» alone lets kon in only while no meaning has all the words
  assert.deepEqual(forms(search(index, "з роком"), "uk-partial"), []);
  assert.deepEqual(forms(search(index, "з ти"), "uk-partial"), ["tu", "kon", "hou aro boma"]);
});

test("numbers: digits and number words find each other", () => {
  const result = search(index, "1");
  assert.equal(result.mode, "meaning");
  assert.deepEqual(
    result.layers.map((l) => [l.id, forms(result, l.id)]),
    [["uk-meaning", ["unu"]]],
  );
  assert.deepEqual(forms(search(index, "десять"), "uk-meaning"), ["dek"]);
  assert.deepEqual(forms(search(index, "один"), "uk-meaning"), ["unu"]);
  assert.deepEqual(forms(search(index, "11f"), "exact"), []);
});

// --- Card and view helpers ---

/**
 * A family tree as nested arrays: `form` or `[form, ...children]`; `*` marks the current form.
 * @param {import('../../site/js/types.js').FamilyNode} node
 * @returns {unknown}
 */
function shape(node) {
  const name = (node.current ? "*" : "") + node.form;
  return node.children.length ? [name, ...node.children.map(shape)] : name;
}

test("family: a chain is one tree from its root, whichever member asks", () => {
  const chain = buildIndex({
    ...DATA,
    words: [
      word("duba", "лежати"),
      word("dubatai", "сонний", ["duba", "-tai"]),
      word("dubataipin", "сонливість", ["dubatai", "-pin"]),
    ],
  });
  const fromLeaf = family(chain, "dubataipin");
  assert.deepEqual(fromLeaf.roots, ["duba"]);
  assert.deepEqual(fromLeaf.tree.map(shape), [["duba", ["dubatai", "*dubataipin"]]]);
  assert.deepEqual(fromLeaf.tree[0].children[0].from, ["duba", "-tai"]);
  assert.deepEqual(fromLeaf.tree[0].shorts, ["лежати"]);
  assert.deepEqual(family(chain, "duba").tree.map(shape), [["*duba", ["dubatai", "dubataipin"]]]);
});

test("family: a compound has a tree under each of its roots", () => {
  const two = buildIndex({
    ...DATA,
    words: [word("bro", "брат"), word("rafi", "друг"), word("brafi", "хлопець", ["bro", "rafi"])],
  });
  const result = family(two, "brafi");
  assert.deepEqual(result.roots, ["bro", "rafi"]);
  assert.deepEqual(result.tree.map(shape), [
    ["bro", "*brafi"],
    ["rafi", "*brafi"],
  ]);
});

test("family: a word with no relatives is alone; an unknown form has no family", () => {
  assert.deepEqual(family(index, "mi"), {
    roots: ["mi"],
    tree: [{ form: "mi", shorts: ["я"], from: null, current: true, children: [] }],
    similar: [],
  });
  assert.deepEqual(family(index, "zzz"), { roots: [], tree: [], similar: [] });
});

test("family: cycles end and trees stop at FAMILY_DEPTH generations", () => {
  const loop = buildIndex({
    ...DATA,
    words: [word("aka", "1", ["bek", "-a"]), word("bek", "2", ["aka", "-e"])],
  });
  assert.deepEqual(family(loop, "aka").tree.map(shape), [["*aka", "bek"]]);
  const forms = ["l0", "l1", "l2", "l3", "l4", "l5", "l6", "l7", "l8"];
  const long = buildIndex({
    ...DATA,
    words: forms.map((f, k) => word(f, f, k ? [forms[k - 1], "-a"] : null)),
  });
  let node = family(long, "l8").tree[0];
  const reached = [node.form];
  while (node.children.length) {
    node = node.children[0];
    reached.push(node.form);
  }
  assert.deepEqual(reached, forms.slice(0, FAMILY_DEPTH + 1));
});

test("family: look-alikes have no recorded from; no suffixes, phrases or tree members", () => {
  const like = buildIndex({
    ...DATA,
    words: [
      word("stul", "сидіти"),
      word("stulkano", "стілець", ["stul", "-kano"]),
      word("stulka", "сідниці"),
      word("stulkana", "анус"),
      word("stulpo", "інше", ["po", "-stul"]),
      word("stul mi", "сиджу"),
      word("ka", "говорити"),
      word("mi", "я"),
      word("mio", "моє"),
      word("par", "вибачати"),
      word("paro", "папа"),
      word("pre", "тому"),
      word("dau", "день"),
      word("predau", "вчора"),
    ],
  });
  const similar = (/** @type {string} */ f) => family(like, f).similar.map((h) => h.form);
  assert.deepEqual(similar("stul"), ["stulka", "stulkana"]);
  assert.deepEqual(similar("stulkano"), ["stulka", "stulkana"]);
  // backward too; the rest `ka` is too short to count as a part
  assert.deepEqual(similar("stulka"), ["stul", "stulkana"]);
  assert.deepEqual(family(like, "stulka").similar[0], { form: "stul", shorts: ["сидіти"] });
  assert.deepEqual(similar("mi"), []); // shorter than three letters
  // three letters count only when the rest is a word
  assert.deepEqual(similar("par"), []);
  assert.deepEqual(similar("paro"), []);
  assert.deepEqual(similar("pre"), ["predau"]);
  assert.deepEqual(similar("predau"), ["pre", "dau"]);
  // a recorded `from` or a phrase gets nothing backward
  assert.deepEqual(similar("stulpo"), []);
  assert.deepEqual(similar("stul mi"), []);
});

test("card helpers: derived forms, suffix words, phrases, sentences, mentions", () => {
  assert.deepEqual(derivedFrom(index, "duba"), ["dubatai"]);
  assert.deepEqual(derivedFrom(index, "vidi"), []);
  assert.deepEqual(suffixWords(index, "-kano"), ["stulkano"]);
  assert.deepEqual(suffixWords(index, "tai"), ["dubatai"]);
  assert.deepEqual(phrasesWith(index, "doke"), ["lu doke", "ta doke"]);
  assert.deepEqual(phrasesWith(index, "lu doke"), []);
  assert.deepEqual(phrasesWith(index, "boma"), ["hou aro boma"]);
  assert.deepEqual(
    sentencesWith(index, "lu doke").map((h) => h.index),
    [1],
  );
  assert.deepEqual(sentencesWith(index, "doke lu"), []);
  assert.equal(sentencesWith(index, "Dubatai")[0].sentence.huli, "Mi naro dubatai");
  assert.deepEqual(mentionsOf(index, "vidi"), ["8"]);
  for (const key of ["mi", "constructor", "__proto__", "toString"]) {
    assert.deepEqual(mentionsOf(index, key), [], key);
  }
});

test("home: rules grouped by number, lettered ones under their number", () => {
  /** @type {(id: string) => import('../../site/js/types.js').SectionInfo} */
  const s = (id) => ({ id, title: id, anchor: "a", file: "rules" });
  const ids = (/** @type {string[]} */ list) =>
    groupSections(list.map(s)).map((g) => [g.section.id, g.subsections.map((x) => x.id)]);
  assert.deepEqual(ids(["1", "3", "3a", "3b", "4", "10", "10a", "11"]), [
    ["1", []],
    ["3", ["3a", "3b"]],
    ["4", []],
    ["10", ["10a"]],
    ["11", []],
  ]);
  // a lettered section without its number, or one without a number, stands alone
  assert.deepEqual(ids(["2a", "2b", "Вступ"]), [
    ["2a", []],
    ["2b", []],
    ["Вступ", []],
  ]);
});

test("home: grammar, pronunciation, particles, suffixes and themes", () => {
  const home = buildIndex({
    ...DATA,
    words: [word("fa", "змусити"), word("bi", "без виконавця"), word("mi", "я")],
    themes: [
      { name: "Частки", words: ["bi", "fa", "zz"] },
      { name: "Займенники", words: ["mi"] },
    ],
    unthemed: ["mi urra"],
    sections: [
      { id: "8", title: "Дієслова", anchor: "a", file: "rules" },
      { id: "8a", title: "Частка fa", anchor: "b", file: "rules" },
      { id: "11c", title: "Словотвір, стан: -tai", anchor: "c", file: "rules" },
      { id: "p5", title: "Наголос", anchor: "d", file: "pronunciation" },
    ],
    suffixes: [
      { form: "-tai", section: "11c", group: "Стан" },
      { form: "-zz", section: null, group: "Інше" },
      { form: "-sta", section: "11c", group: "Стан" },
    ],
  });
  const model = homeModel(home, "Без теми");
  assert.deepEqual(
    model.grammar.map((g) => [g.section.id, g.subsections.map((x) => x.id)]),
    [
      ["8", ["8a"]],
      ["11c", []],
    ],
  );
  assert.deepEqual(
    model.pronunciation.map((x) => x.id),
    ["p5"],
  );
  // particles in the order of their theme (by the alphabet), not of the words
  assert.deepEqual(model.particles, [
    { form: "bi", shorts: ["без виконавця"] },
    { form: "fa", shorts: ["змусити"] },
  ]);
  assert.deepEqual(
    model.suffixes.map((g) => [g.name, g.suffixes.map((x) => [x.form, x.section?.id ?? null])]),
    [
      [
        "Стан",
        [
          ["-tai", "11c"],
          ["-sta", "11c"],
        ],
      ],
      ["Інше", [["-zz", null]]],
    ],
  );
  assert.deepEqual(
    model.themes.map(([name]) => name),
    ["Частки", "Займенники", "Без теми"],
  );
});

test("spellingOf gives the dictionary's spelling, whatever the case of the query", () => {
  const names = buildIndex({ ...DATA, words: [{ ...word("hou aro", "x"), spelling: "Hou Aro" }] });
  assert.equal(spellingOf(names, "hou aro"), "Hou Aro");
  assert.equal(spellingOf(names, "zuzu"), "zuzu");
  for (const query of ["Hou Aro", "hou aro", "HOU ARO"]) {
    assert.equal(search(names, query).gloss[0].form, "hou aro", query);
  }
});

/**
 * A word with a note and `nosuf` per meaning.
 * @param {{note: import('../../site/js/types.js').Run[] | null, nosuf?: string[]}[]} rows
 */
function noted(rows) {
  const base = word("x", "y");
  const meanings = rows.map((r) => ({ ...base.meanings[0], nosuf: [], ...r }));
  return { ...base, meanings };
}

test("cardNotes: a note stays under its meaning, a shared one only under the first", () => {
  const note = [{ t: "сам " }, { w: "hubu" }];
  const other = [{ t: "інша" }];
  assert.deepEqual(cardNotes(noted([{ note }, { note: null }, { note }, { note: other }])), {
    meanings: [note, null, null, other],
    suffixes: [],
  });
});

test("cardNotes: a note with nosuf explains the suffixes, one item per reason", () => {
  const note = [
    { w: "-tai" },
    { t: " не додають: a; b — " },
    { w: "xpin" },
    { t: "; " },
    { w: "-kano" },
    { t: " і " },
    { w: "-pin" },
    { t: " не додають: c; сказане — " },
    { w: "xx" },
  ];
  const nosuf = ["-kano", "-tai", "-pin"];
  assert.deepEqual(
    cardNotes(
      noted([
        { note, nosuf },
        { note, nosuf },
      ]),
    ),
    {
      meanings: [null, null],
      suffixes: [[{ w: "-tai" }, { t: " не додають: a; b — " }, { w: "xpin" }], note.slice(4)],
    },
  );
  assert.deepEqual(
    cardNotes(noted([{ note: null, nosuf: ["-pin", "-sta"] }])).suffixes,
    [[{ w: "-pin" }], [{ w: "-sta" }]],
    "without a note",
  );
});

test("view helpers: counts for the status line", () => {
  assert.deepEqual(counts(search(index, "vidi")), { words: 1, sentences: 7 });
  const glossed = search(index, "mi vidi stulkano");
  assert.equal(glossed.mode, "gloss");
  assert.deepEqual(counts(glossed), { words: 3, sentences: 1 });
  assert.deepEqual(counts(search(index, "бачити")), { words: 1, sentences: 0 });
  assert.deepEqual(counts(search(index, "mi dudek")), { words: 2, sentences: 0 });
});

test("view helpers: section neighbours and suffix records", () => {
  /** @type {import('../../site/js/types.js').SectionInfo[]} */
  const sections = [
    { id: "1", title: "A", anchor: "a", file: "rules" },
    { id: "2", title: "B", anchor: "c", file: "rules" },
    { id: "2a", title: "C", anchor: "e", file: "rules" },
    { id: "p1", title: "D", anchor: "f", file: "pronunciation" },
  ];
  const withSections = buildIndex({ ...DATA, sections });
  assert.deepEqual(sectionNav(withSections, "1"), {
    section: sections[0],
    previous: null,
    next: sections[1],
  });
  assert.deepEqual(sectionNav(withSections, "2a"), {
    section: sections[2],
    previous: sections[1],
    next: null,
  });
  assert.equal(sectionNav(withSections, "9"), null);
  // neighbours stay within one file
  assert.deepEqual(sectionNav(withSections, "p1"), {
    section: sections[3],
    previous: null,
    next: null,
  });
  assert.deepEqual(suffixOf(index, "-TAI"), {
    form: "-tai",
    section: "11c",
    group: "Стан",
  });
  assert.equal(suffixOf(index, "tai"), null);
  assert.equal(suffixOf(index, "-zzz"), null);
});
