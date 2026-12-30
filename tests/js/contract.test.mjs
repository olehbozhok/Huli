// Contract test: the data.json that `python huli.py build` writes, through the
// search core. A change of the schema on either side fails here.
// Uses process.env.PYTHON, or `python`.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";

import {
  SCHEMA,
  buildIndex,
  cardNotes,
  decompose,
  endingOf,
  family,
  homeModel,
  sectionNav,
  phrasesWith,
  search,
  sentencesWith,
  spellingOf,
  suffixWords,
} from "../../site/js/search.js";
import { normalize } from "../../site/js/text.js";

const ROOT = fileURLToPath(new URL("../..", import.meta.url));

/** @type {string} */
let temp;
/** @type {import('../../site/js/types.js').Data} */
let data;
/** @type {import('../../site/js/types.js').Index} */
let index;

before(() => {
  temp = mkdtempSync(join(tmpdir(), "huli-contract-"));
  const out = join(temp, "site");
  execFileSync(process.env.PYTHON || "python", ["huli.py", "build", "--out", out], {
    cwd: ROOT,
    stdio: ["ignore", "ignore", "inherit"],
  });
  data = JSON.parse(readFileSync(join(out, "data.json"), "utf8"));
  index = buildIndex(data);
});

after(() => {
  rmSync(temp, { recursive: true, force: true });
});

/**
 * @param {import('../../site/js/types.js').SearchResult} result
 * @param {string} id
 */
function formsIn(result, id) {
  const layer = result.layers.find((l) => l.id === id);
  return layer ? layer.hits.map((h) => ("form" in h ? h.form : "")) : [];
}

test("the data has the schema the code reads", () => {
  assert.equal(data.schema, SCHEMA);
  assert.ok(data.words.length > 200);
  assert.ok(data.sentences.length > 400);
  for (const word of data.words) {
    assert.equal(typeof word.form, "string");
    assert.ok(Array.isArray(word.meanings) && word.meanings.length > 0, word.form);
    for (const meaning of word.meanings) {
      for (const run of meaning.uk) assert.ok("t" in run || "w" in run, word.form);
    }
  }
});

test("every form is found exactly by itself, a suffix row as a suffix", () => {
  for (const word of data.words) {
    const result = search(index, word.form);
    if (word.form.startsWith("-")) {
      assert.deepEqual(formsIn(result, "suffix"), [word.form], word.form);
    } else if (word.form.includes(" ")) {
      assert.equal(result.mode, "gloss", word.form);
      assert.deepEqual(
        result.gloss.map((g) => [g.form, g.match]),
        [[word.form, "phrase"]],
        word.form,
      );
    } else {
      assert.deepEqual(formsIn(result, "exact"), [word.form], word.form);
    }
  }
});

test("a word not derived by a rule has no from, so it is a root of its family", () => {
  const roots = data.words.filter((w) => w.from === null);
  assert.ok(roots.length > 0);
  for (const word of data.words) {
    if (word.from) assert.notEqual(word.from[0], word.form, word.form);
  }
  const ukraina = data.words.find((w) => w.form === "ukraina");
  assert.ok(ukraina);
  assert.equal(ukraina.from, null);
  assert.deepEqual(family(index, "ukraina").roots, ["ukraina"]);
});

test("ordinal numbers end in an ending, which is no suffix", () => {
  const dua = data.words.find((w) => w.form === "dua");
  assert.deepEqual(dua?.from, ["du", "-a"]);
  assert.deepEqual(endingOf(index, "-a"), { form: "-a", section: "10a" });
  assert.ok(!data.suffixes.some((s) => s.form === "-a"));
  const kvina = decompose(index, "kvina"); // not in the dictionary
  assert.deepEqual([kvina?.base.form, kvina?.suffixes], ["kvin", ["-a"]]);
  assert.deepEqual(
    family(index, "du")
      .tree[0].children.map((n) => n.form)
      .includes("dua"),
    true,
  );
});

test("a word built from real suffixes decomposes to its base", () => {
  const derived = data.words.find((w) => w.from?.length === 2 && w.from[1] === "-tai");
  assert.ok(derived, "a word with -tai");
  const pin = data.suffixes.find((s) => s.form === "-pin");
  assert.ok(pin);
  const query = derived.form + "pin";
  const found = decompose(index, query);
  assert.ok(found);
  assert.equal(found.base.form, derived.from[0]);
  assert.deepEqual(found.suffixes, ["-tai", "-pin"]);
  assert.deepEqual(
    found.steps.map((s) => [s.form, s.known]),
    [
      [derived.form, true],
      [query, index.words.has(query)],
    ],
  );
  assert.ok(suffixWords(index, "-tai").includes(derived.form));
});

test("the Ukrainian examples of the design", () => {
  /** @param {string} query */
  const found = (query) => {
    const result = search(index, query);
    return result.layers.flatMap((l) => formsIn(result, l.id));
  };
  assert.ok(found("бачу").includes("vidi"));
  assert.ok(found("людей").includes("lin"));
  assert.equal(formsIn(search(index, "сонний"), "uk-meaning")[0], "dubatai");
  assert.ok(formsIn(search(index, "новим"), "uk-word").includes("hou aro boma"));
});

test("lu doke is glossed as one phrase", () => {
  const result = search(index, "Mi lu doke");
  assert.deepEqual(
    result.gloss.map((g) => [g.text, g.form, g.match]),
    [
      ["mi", "mi", "exact"],
      ["lu doke", "lu doke", "phrase"],
    ],
  );
});

/**
 * Forms of a result in display order, over all meaning layers.
 * @param {string} query
 */
function meaningForms(query) {
  const result = search(index, query);
  assert.equal(result.mode, "meaning", query);
  return result.layers.flatMap((l) => formsIn(result, l.id));
}

// Regression cases from the review of the page on real data. Where the
// dictionary has one clear answer it is checked exactly; elsewhere, that it
// is found, or that the noise is gone.

test("Ukrainian forms that endings miss: irregular forms and alternations", () => {
  /** @type {[string, string][]} Query, the first form found. */
  const first = [
    ["ночі", "nokto"],
    ["вечора", "vekto"],
    ["вітру", "vindo"],
    ["стільця", "stulkano"],
    ["друзі", "rafi"],
    ["хлопця", "brafi"],
    ["мене", "mi"],
    ["тобі", "tu"],
    ["йду", "iri"],
    ["п'ю", "nomo"],
    ["хочу", "voli"],
    ["можу", "moga"],
    ["плачу", "blubu"],
    ["сиджу", "stul"],
    ["чую", "murr"],
    ["маю", "ima"],
    ["живу", "kura"],
    ["днів", "dau"],
    ["бачиш", "vidi"],
    ["бачимо", "vidi"],
    ["говорить", "luma"],
    ["часу", "tempo"],
    ["на добраніч", "nokto boma"],
  ];
  for (const [query, form] of first) assert.equal(meaningForms(query)[0], form, query);
  assert.ok(meaningForms("сонйи").includes("dubatai"), "a typo of сонний");
  assert.ok(meaningForms("року").includes("aro"));
  assert.ok(meaningForms("їм").includes("komo"));
  const what = meaningForms("що це");
  assert.ok(what.includes("ke") && what.includes("to"), "що це");
});

test("one-word meanings: the query word in another form is exact", () => {
  /** @type {[string, string][]} */
  const exact = [
    ["року", "aro"],
    ["кольору", "varna"],
    ["ночі", "nokto"],
    ["ночей", "nokto"],
    ["вечора", "vekto"],
    ["бачу", "vidi"],
  ];
  for (const [query, form] of exact) {
    assert.deepEqual(formsIn(search(index, query), "uk-meaning"), [form], query);
  }
});

test("apostrophes do not matter; whole words with a typo are found", () => {
  // prettier-ignore
  const found = [
    ["память", "mnemo"], ["пам'ять", "mnemo"], ["пам’ять", "mnemo"], ["памʼять", "mnemo"],
    ["пямять", "mnemo"], ["памяті", "mnemo"], ["памьять", "mnemo"],
    ["пам'ятати", "mnemo"], ["памятати", "mnemo"],
    ["зєднувати", "gepa"], ["з’єднувати", "gepa"], ["імя", "nami"], ["здоровя", "zdorpin"],
    ["сонйи", "dubatai"], ["людниа", "lin"], ["привт", "huli"], ["дякю", "doke"],
    ["втомленйи", "vema"],
  ];
  for (const [query, form] of found) assert.ok(meaningForms(query).includes(form), query);
  for (const query of ["память", "пам'ять", "імя", "ім'я"]) {
    assert.ok(formsIn(search(index, query), "uk-meaning").length > 0, query);
  }
});

test("the alternation and the word fuzzy add no noise to the reviewers' noise queries", () => {
  /** @type {[string, string[]][]} Query, every form it finds. */
  // prettier-ignore
  const unchanged = [
    [
      "про",
      [
        "iri", "prosto", "luma", "par", "kura", "iripin", "parnan", "parpin", "prostopin",
        "kurapin", "partai", "gepanan", "partaipin", "partaista", "juva", "har urra",
        "kanan", "balabalasta", "lu doke",
      ],
    ],
    // a known form of «знати» is no typo of «знак» (bupo); sta ven has «знає», another form
    ["знаю", ["ven", "mava ven", "ventai", "ventaipin", "ventaista", "sta ven"]],
    ["коли", ["kale"]],
    // the word fuzzy adds dau («доба») after the rest
    ["добра", ["boma", "bomapin", "rakto boma", "dakto boma", "vekto boma", "nokto boma", "dau"]],
  ];
  for (const [query, expected] of unchanged) {
    assert.deepEqual(meaningForms(query), expected, query);
  }
});

test("a verb with a prefix finds the verb without it", () => {
  /** @type {[string, string][]} Query, the base verb. */
  const verbs = [
    ["побачити", "vidi"],
    ["побачив", "vidi"],
    ["поїсти", "komo"],
    ["поїв", "komo"],
    ["з'їв", "komo"],
    ["випити", "nomo"],
    ["вип'ю", "nomo"],
    ["заплакати", "blubu"],
    ["заплачу", "blubu"],
    ["прийти", "iri"],
    ["прийшов", "iri"],
    ["зможу", "moga"],
    ["створив", "tsuku"],
  ];
  for (const [query, form] of verbs) assert.ok(meaningForms(query).includes(form), query);
  assert.equal(search(index, "випити").layers.at(-1)?.id, "uk-bare");
  // prettier-ignore
  const whole = [
    "дорога", "погода", "людина", "завтра", "перед", "початок", "загадка", "порада", "відомий", "перемога",
    "вибачати", "забути", "забувати", "перебувати", "допомогти", "наповнювати",
  ];
  for (const query of whole) assert.deepEqual(formsIn(search(index, query), "uk-bare"), [], query);
});

test("a verb leads to its root right after the exact meanings", () => {
  /** @type {[string, string][]} */
  const first = [
    ["побачити", "vidi"],
    ["побачила", "vidi"],
    ["почути", "murr"],
    ["почую", "murr"],
    ["пожартувати", "saka"],
    ["подякувати", "doke"],
    ["поїсти", "komo"],
    ["випити", "nomo"],
    ["вип'ю", "nomo"],
    ["посумувати", "sabi"],
    ["подзвонити", "bemm"],
    ["побалакати", "ka"],
    ["сісти", "stul"],
    ["дізнатися", "ven"],
    ["пробачити", "par"],
    ["пробачать", "par"],
    ["вибачати", "par"],
    ["злам", "krekpin"],
    ["кращати", "bomasta"],
    ["залежить", "de"],
    ["спати", "dubataista"],
    ["подяку", "dokepin"],
    ["голодний", "komotai"],
  ];
  for (const [query, form] of first) assert.equal(meaningForms(query)[0], form, query);
  for (const query of ["пробачити", "пробачать", "вибачати"]) {
    assert.ok(!meaningForms(query).includes("vidi"), query);
  }
  for (const query of ["погода", "дорога", "завтра", "людина"]) {
    const { layers } = search(index, query);
    assert.ok(!layers.some((l) => l.id === "uk-root" || l.id === "uk-bare"), query);
  }
});

test("ставати in every tense; verbs in the past, the future and the imperative", () => {
  for (const query of ["стаю", "стаєш", "стає", "стають", "стану", "став", "стала", "стати"]) {
    assert.deepEqual(formsIn(search(index, query), "uk-meaning"), ["sta"], query);
  }
  /** @type {[string, string][]} */
  const first = [
    ["знаю", "ven"],
    ["знала", "ven"],
    ["бачив", "vidi"],
    ["бачила", "vidi"],
    ["бачитиму", "vidi"],
    ["лежала", "duba"],
    ["їв", "komo"],
    ["їстиму", "komo"],
    ["пив", "nomo"],
    ["чула", "murr"],
    ["був", "lena"],
    ["мала", "ima"],
    ["маєш", "ima"],
    ["мало", "mala"],
    ["йшов", "iri"],
    ["піду", "iri"],
    ["люблю", "hubu"],
    ["росте", "gadu"],
    ["забув", "zahu"],
    ["вибач", "par"],
    ["пробачте", "par"],
    ["допоможи", "hapo"],
    ["спілкуюся", "ka"],
    ["жартую", "saka"],
    ["дякуємо", "doke"],
    ["мети", "tasanan"],
    ["імені", "nami"],
    ["ранку", "rakto"],
    ["дівчат", "srafi"],
    ["стільцем", "stulkano"],
    ["їжу", "komonan"],
    ["готові", "rado"],
  ];
  for (const [query, form] of first) assert.equal(meaningForms(query)[0], form, query);
});

test("suffixes come after every word in the search by meaning", () => {
  for (const query of ["стан", "дії", "хочеться", "результат", "більше", "те", "ознаки"]) {
    const forms = meaningForms(query);
    const at = forms.findIndex((f) => f.startsWith("-"));
    assert.ok(at > 0, `${query}: ${forms}`);
    assert.ok(
      forms.slice(at).every((f) => f.startsWith("-")),
      `${query}: ${forms}`,
    );
  }
  assert.deepEqual(formsIn(search(index, "мимовільна"), "uk-suffix"), ["-tai"]);
});

test("compound numbers lead to the section on numbers", () => {
  // prettier-ignore
  const numbers = [
    "dudek", "dudeka", "tritsent", "dudek tri", "dudek tria", "dek unu", "mil nautsent",
    "Mi vidi dudek tria lin", "20", "1900",
  ];
  for (const query of numbers) assert.equal(search(index, query).numbers, "10a", query);
  assert.ok(sectionNav(index, "10a")?.section.title);
  for (const query of [
    "du",
    "dua",
    "du lin",
    "predaudau",
    "mi vidi",
    "двадцять",
    "5",
    "-pin",
    "",
  ]) {
    assert.equal(search(index, query).numbers, null, query);
  }
});

test("a translation has no prose of the reference after it", () => {
  const found = data.sentences.find((s) => s.huli === "Hou Aro boma!");
  assert.equal(found?.uk, "З Новим роком!");
});

test("Ukrainian noise is gone: short stems and section references", () => {
  assert.ok(!meaningForms("мене").includes("anpiu"), "мен ~ менш");
  assert.ok(!meaningForms("можу").includes("stulkano"), "мож ~ можна");
  assert.equal(
    search(index, "про").layers.find((l) => l.id === "uk-stem"),
    undefined,
    "про ~ простий",
  );
  for (const word of data.words) {
    for (const m of word.meanings) {
      const text = m.uk.map((r) => ("t" in r ? r.t : "")).join("");
      if (!/\(розділ/.test(text)) continue;
      assert.ok(!meaningForms("розділ").includes(word.form), word.form);
    }
  }
});

test("number words and digits find the same numbers", () => {
  /** @type {[string, string][]} */
  const numbers = [
    ["п'ять", "kvin"],
    ["пʼять", "kvin"],
    ["п’ять", "kvin"],
    ["5", "kvin"],
    ["десять", "dek"],
    ["сто", "tsent"],
  ];
  for (const [query, form] of numbers) {
    const result = search(index, query);
    assert.deepEqual(formsIn(result, "uk-meaning"), [form], query);
  }
  assert.ok(!meaningForms("десять").includes("lena"), "десять ~ десь");
});

test("Latin: compounds, corrected decompositions, look-alikes, suffixes", () => {
  /** @param {string} query */
  const parts = (query) => {
    const layer = search(index, query).layers.find((l) => l.id === "compound");
    return layer?.id === "compound" ? layer.hits[0].parts.map((p) => p.form) : [];
  };
  assert.deepEqual(parts("dudek"), ["du", "dek"]);
  assert.deepEqual(parts("tritsent"), ["tri", "tsent"]);
  for (const query of ["dubataipinn", "dubatapin"]) {
    const layer = search(index, query).layers.find((l) => l.id === "near");
    assert.ok(layer?.id === "near", query);
    assert.deepEqual([layer.hits[0].base.form, layer.hits[0].suffixes], ["dubatai", ["-pin"]]);
  }
  assert.deepEqual(formsIn(search(index, "vіdі"), "exact"), ["vidi"]);
  assert.deepEqual(formsIn(search(index, "-pin"), "suffix"), ["-pin"]);
});

test("the glosser: phrases with their words, clauses, deepest steps, compounds", () => {
  /** @param {string} query */
  const rows = (query) => search(index, query).gloss;
  const phrase = rows("mi ta doke tu");
  assert.deepEqual(
    phrase.map((g) => [g.form, g.match]),
    [
      ["mi", "exact"],
      ["ta doke", "phrase"],
      ["tu", "exact"],
    ],
  );
  assert.deepEqual(
    phrase[1].alternative.map((g) => g.form),
    ["ta", "doke"],
  );
  assert.deepEqual(
    rows("mi lu, doke tu").map((g) => g.form),
    ["mi", "lu", "doke", "tu"],
  );
  const derived = rows("mi stultaistapin")[1];
  assert.deepEqual([derived.form, derived.suffixes], ["stultaista", ["-pin"]]);
  const compound = rows("mi dudek")[1];
  assert.deepEqual(
    [compound.match, compound.parts.map((p) => p.form)],
    ["compound", ["du", "dek"]],
  );
});

test("cards: fixed phrases with a word; sentences listed once", () => {
  const phrases = phrasesWith(index, "doke");
  assert.ok(phrases.includes("lu doke") && phrases.includes("ta doke"));
  for (const form of ["mi", "tu", "vidi", "lin"]) {
    const texts = sentencesWith(index, form).map((h) => normalize(h.sentence.huli));
    assert.equal(new Set(texts).size, texts.length, form);
  }
});

test("the stul family is one tree from any member, with stulka and stulkana alike", () => {
  /** @param {import('../../site/js/types.js').FamilyNode} node @returns {unknown} */
  const shape = (node) => [node.form, node.children.map(shape)];
  const fromRoot = family(index, "stul");
  assert.deepEqual(fromRoot.roots, ["stul"]);
  assert.deepEqual(fromRoot.tree[0].current, true);
  const forms = fromRoot.tree[0].children.map((n) => n.form);
  assert.ok(forms.includes("stulkano") && forms.includes("stultai"), forms.join());
  for (const form of ["stulkano", "stultai"]) {
    const result = family(index, form);
    assert.deepEqual(result.tree.map(shape), fromRoot.tree.map(shape), form);
    assert.deepEqual(result.roots, ["stul"], form);
    const similar = result.similar.map((h) => h.form);
    assert.ok(similar.includes("stulka") && similar.includes("stulkana"), form);
  }
  const similar = (/** @type {string} */ f) => family(index, f).similar.map((h) => h.form);
  for (const form of ["par", "har", "nar"]) assert.deepEqual(similar(form), [], form);
  assert.deepEqual(similar("predau").sort(), ["dau", "pre"]);
  assert.ok(similar("stulka").includes("stul"));
  const duba = family(index, "dubatai");
  assert.deepEqual(duba.roots, ["duba"]);
  assert.ok(duba.tree[0].children.some((n) => n.form === "dubatai" && n.current));
});

test("home and sections: both references, navigation within a file", () => {
  const home = homeModel(index, "Без теми");
  const rules = data.sections.filter((s) => s.file === "rules");
  const counted = home.grammar.reduce((n, g) => n + 1 + g.subsections.length, 0);
  assert.equal(counted, rules.length);
  assert.ok(home.grammar.find((g) => g.section.id === "3")?.subsections.some((s) => s.id === "3a"));
  assert.ok(home.pronunciation.length > 0);
  assert.ok(home.pronunciation.some((s) => s.id === "p5" && s.title === "Наголос"));
  const particles = home.particles.map((h) => h.form);
  assert.ok(particles.includes("fa"));
  assert.deepEqual(particles, [...particles].sort());
  assert.deepEqual(
    home.suffixes.map((g) => [g.name, g.suffixes.map((s) => s.form)]),
    [
      ["Річ", ["-kano", "-nan", "-pin"]],
      ["Стан", ["-tai", "-sta"]],
    ],
  );
  assert.ok(
    home.suffixes.every((g) => g.suffixes.every((s) => s.section !== null)),
    "every suffix has its section",
  );
  const first = /** @type {NonNullable<ReturnType<typeof sectionNav>>} */ (sectionNav(index, "p1"));
  assert.equal(first.previous, null);
  assert.equal(sectionNav(index, rules[rules.length - 1].id)?.next, null);
});

test("notes: hubu under its noun meaning, gadu by reason after the rest", () => {
  /** @param {string} form */
  const notes = (form) => {
    const word = index.words.get(form);
    assert.ok(word, form);
    return cardNotes(word);
  };
  /** @param {import('../../site/js/types.js').Run[]} runs */
  const text = (runs) => runs.map((r) => ("w" in r ? r.w : r.t)).join("");
  const hubu = notes("hubu");
  const noted = hubu.meanings.filter((n) => n !== null);
  assert.equal(noted.length, 1);
  assert.equal(hubu.meanings[0], null);
  assert.ok(noted[0]?.some((r) => "w" in r && r.w === "hubupin"));
  assert.deepEqual(
    hubu.suffixes.map((r) => text(r).split(" не додають")[0]),
    ["-kano"],
  );
  const gadu = notes("gadu");
  assert.deepEqual(gadu.meanings, [null]);
  assert.deepEqual(
    gadu.suffixes.map((r) => text(r).split(" не додають")[0]),
    ["-tai", "-nan"],
  );
  for (const word of data.words) {
    for (const reason of cardNotes(word).suffixes) {
      assert.ok("w" in reason[0] && reason[0].w.startsWith("-"), word.form);
    }
  }
});

test("names keep the dictionary's spelling", () => {
  assert.equal(spellingOf(index, "hou aro"), "Hou Aro");
  assert.equal(spellingOf(index, "ukraina"), "Ukraina");
  assert.equal(search(index, "HOU aro").gloss[0].form, "hou aro");
  for (const word of data.words) {
    assert.equal(normalize(word.spelling), word.form);
    if (word.reading) assert.equal(word.reading.length, word.spelling.length, word.form);
  }
});

test("mu finds no similar words", () => {
  assert.deepEqual(formsIn(search(index, "mu"), "similar"), []);
});

test("every search is fast", () => {
  const queries = [
    ...data.words.map((w) => w.form),
    ...data.words.map((w) => w.meanings[0].short),
    ...data.words.map((w) => w.form + "pin"),
    ...data.sentences.slice(0, 50).map((s) => s.huli),
  ];
  for (const query of queries.slice(0, 20)) search(index, query); // warm up
  let slowest = 0;
  let slowestQuery = "";
  const start = performance.now();
  for (const query of queries) {
    const begin = performance.now();
    search(index, query);
    const took = performance.now() - begin;
    if (took > slowest) [slowest, slowestQuery] = [took, query];
  }
  const average = (performance.now() - start) / queries.length;
  const built = performance.now();
  buildIndex(data);
  const indexTime = performance.now() - built;
  console.log(
    `# ${queries.length} queries: average ${average.toFixed(3)} ms, ` +
      `slowest ${slowest.toFixed(2)} ms (${slowestQuery}); buildIndex ${indexTime.toFixed(2)} ms`,
  );
  assert.ok(average < 2, `average ${average} ms`);
  assert.ok(slowest < 25, `slowest ${slowest} ms for ${slowestQuery}`);
});
