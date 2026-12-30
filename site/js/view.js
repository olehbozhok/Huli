// @ts-check
// DOM of the page: results, word and suffix cards, sections, themes.
// Data reaches the DOM only through createElement and text nodes; the one
// exception is the section HTML (see renderSection).

import { SECTION_FILES, formatHash, isHttps, sectionHref, sourceHref, wordHref } from "./route.js";
import {
  cardNotes,
  endingOf,
  family,
  homeModel,
  mentionsOf,
  phrasesWith,
  sectionNav,
  sentencesWith,
  spellingOf,
  suffixOf,
  suffixWords,
  wordHit,
} from "./search.js";
import { normalize, readingParts, splitWords, tokenize } from "./text.js";

/** @typedef {import('./types.js').Index} Index */
/** @typedef {import('./types.js').Word} Word */
/** @typedef {import('./types.js').Run} Run */
/** @typedef {import('./types.js').WordHit} WordHit */
/** @typedef {import('./types.js').MeaningHit} MeaningHit */
/** @typedef {import('./types.js').FamilyNode} FamilyNode */
/** @typedef {import('./types.js').SectionGroup} SectionGroup */
/** @typedef {import('./types.js').Decomposition} Decomposition */
/** @typedef {import('./types.js').Compound} Compound */
/** @typedef {import('./types.js').SentenceHit} SentenceHit */
/** @typedef {import('./types.js').SectionInfo} SectionInfo */
/** @typedef {import('./types.js').Layer} Layer */
/** @typedef {import('./types.js').GlossItem} GlossItem */
/** @typedef {import('./types.js').SearchResult} SearchResult */

/** Language tag of Huli text. */
export const HULI = "art-x-huli";

/** How many sentences a card shows at first. */
const CARD_SENTENCES = 5;

/**
 * The Ukrainian noun after a number: 1 слово, 2 слова, 5 слів.
 * @param {number} n
 * @param {readonly [string, string, string]} forms One, a few, many.
 * @returns {string}
 */
export function plural(n, forms) {
  const [one, few, many] = forms;
  const tens = n % 100;
  const last = n % 10;
  if (tens >= 11 && tens <= 14) return many;
  if (last === 1) return one;
  if (last >= 2 && last <= 4) return few;
  return many;
}

const WORDS = /** @type {const} */ (["слово", "слова", "слів"]);
const SENTENCES = /** @type {const} */ (["речення", "речення", "речень"]);
const SECTIONS = /** @type {const} */ (["розділ", "розділи", "розділів"]);

/** Every text of the interface. */
export const TEXT = Object.freeze({
  title: "Huli — словник",
  results: (/** @type {string} */ q) => `Результати пошуку: «${q}»`,
  layers: Object.freeze({
    exact: "Точно",
    suffix: "Суфікс",
    decomposition: "Розклад",
    alsoReads: "Також читається як",
    compound: "Можливо, складене",
    near: "Можливо, розклад",
    similar: "Схожі",
    prefix: "Починається з",
    sentences: "У реченнях",
    "uk-meaning": "Точно",
    "uk-root": "Найближче слово",
    "uk-word": "Слово є в значенні",
    "uk-stem": "Схоже: та сама основа",
    "uk-prefix": "Схоже: початок слова",
    "uk-fuzzy": "Схоже",
    "uk-partial": "Схоже: не всі слова",
    "uk-note": "Є в примітці",
    "uk-bare": "Схоже: без префікса",
    "uk-suffix": "Суфікси",
  }),
  gloss: "По словах",
  numbers: "Як складають числа",
  glossOr: "або: ",
  guess: "?",
  guessTitle: "непевно: найближче схоже",
  guessSpoken: " (непевно)",
  glossNone: "немає в словнику",
  more: (/** @type {number} */ n) => `ще ${n}`,
  moreWords: (/** @type {number} */ n) => `Показати ще ${n} ${plural(n, WORDS)}`,
  moreSentences: (/** @type {number} */ n) => `Показати ще ${n} ${plural(n, SENTENCES)}`,
  notFound: (/** @type {string} */ q) => [`Слова `, q, ` у словнику немає.`],
  nothingFor: (/** @type {string} */ q) => [`За запитом `, q, ` нічого не знайдено.`],
  browse: "Переглянути словник за темами",
  found: (/** @type {number} */ words, /** @type {number} */ sentences) =>
    sentences ? `Знайдено слів: ${words}, речень: ${sentences}.` : `Знайдено слів: ${words}.`,
  noStress: "наголос ще не записано",
  meanings: "Значення",
  section: (/** @type {string} */ id) => `розділ ${id}`,
  from: "Утворено від",
  family: "Родина слова",
  familySimilar: "Схожі за формою",
  phrases: "У сполуках",
  mentions: "Згадано в розділах",
  sentencesTitle: "Речення",
  noSuffixes: "Які суфікси не додають",
  suffixSection: "Розділ",
  suffixWords: "Слова з цим суфіксом",
  ending: (/** @type {string} */ id) => `закінчення, розділ ${id}`,
  noSuffixWords: "Слів із цим суфіксом у словнику ще немає.",
  unknownWord: (/** @type {string} */ form) => [`Слова `, form, ` у словнику немає.`],
  searchFor: (/** @type {string} */ form) => `Шукати «${form}»`,
  unknownSection: (/** @type {string} */ id) => `Розділу «${id}» у довіднику немає.`,
  loadingSection: "Завантаження розділу…",
  sectionError: "Не вдалося завантажити розділ.",
  github: "Відкрити на GitHub",
  previous: "Попередній розділ",
  next: "Наступний розділ",
  sectionNav: "Сусідні розділи",
  home: "Huli: словник і граматика",
  grammar: "Граматика",
  sectionCount: (/** @type {number} */ n) => `${n} ${plural(n, SECTIONS)}`,
  pronunciation: "Вимова й письмо",
  particles: "Частки",
  suffixes: "Суфікси",
  themes: "Словник за темами",
  unthemed: "Без теми",
  loading: "Завантаження словника…",
  networkError: "Не вдалося завантажити словник. Перевірте з’єднання з мережею.",
  searchError: "Під час пошуку сталася помилка. Спробуйте змінити запит.",
  retry: "Спробувати ще раз",
  updated: "Сторінку оновлено, перезавантажте її.",
  reload: "Перезавантажити",
  revision: (/** @type {string} */ r) => `Дані: ревізія ${r}`,
});

// --- Elements ---

/**
 * @typedef {object} Options
 * @property {string} [className]
 * @property {string} [href]
 * @property {string} [lang]
 * @property {string} [title]
 * @property {Record<string, string>} [attrs]
 */

/** @typedef {Node | string | null | undefined | false} Child */

/**
 * Create an element; strings among the children become text nodes.
 * @template {keyof HTMLElementTagNameMap} K
 * @param {K} tag
 * @param {Options} [options]
 * @param {Child[]} [children]
 * @returns {HTMLElementTagNameMap[K]}
 */
export function el(tag, options = {}, children = []) {
  const node = document.createElement(tag);
  if (options.className) node.className = options.className;
  if (options.lang) node.lang = options.lang;
  if (options.title) node.title = options.title;
  if (options.href !== undefined) node.setAttribute("href", options.href);
  for (const [name, value] of Object.entries(options.attrs ?? {})) node.setAttribute(name, value);
  for (const child of children) {
    if (child !== null && child !== undefined && child !== false) node.append(child);
  }
  return node;
}

/**
 * A link to a form's card, in the dictionary's spelling.
 * @param {Index} index
 * @param {string} form Normalized form.
 * @returns {HTMLAnchorElement}
 */
function wordLink(index, form) {
  return el("a", { href: wordHref(form), lang: HULI }, [spellingOf(index, form)]);
}

/**
 * A link to a section.
 * @param {string} id
 * @param {string} [label]
 * @returns {HTMLAnchorElement}
 */
function sectionLink(id, label = TEXT.section(id)) {
  return el("a", { href: sectionHref(id) }, [label]);
}

/**
 * A part of a formula: a form or a suffix links to its card, an ending
 * (`-a`), which has no card, to the section that describes it.
 * @param {Index} index
 * @param {string} part
 * @returns {HTMLAnchorElement}
 */
function partLink(index, part) {
  const ending = endingOf(index, part);
  if (!ending) return wordLink(index, part);
  return el(
    "a",
    { href: sectionHref(ending.section), lang: HULI, title: TEXT.ending(ending.section) },
    [part],
  );
}

/**
 * Formula parts joined with « + », each a link.
 * @param {Index} index
 * @param {string[]} parts
 * @returns {Child[]}
 */
function formulaLinks(index, parts) {
  return joined(
    parts.map((p) => partLink(index, p)),
    " + ",
  );
}

/**
 * Children joined by a separator.
 * @param {Child[]} items
 * @param {string} separator
 * @returns {Child[]}
 */
function joined(items, separator) {
  return items.flatMap((item, k) => (k === 0 ? [item] : [separator, item]));
}

/**
 * Text with a highlighted query word: `Слова «x» у словнику немає`.
 * @param {string[]} pieces Text, the word, text.
 * @param {string} [lang] Language of the word, when it is Huli.
 * @returns {HTMLParagraphElement}
 */
function sentenceWithWord(pieces, lang) {
  const [before, word, after] = pieces;
  return el("p", { className: "notice" }, [
    before,
    el("strong", {}, ["«", el("span", { lang }, [word]), "»"]),
    after,
  ]);
}

/**
 * A heading that takes focus after navigation.
 * @template {"h1" | "h2"} K
 * @param {K} tag
 * @param {Child[]} children
 * @param {{lang?: string, className?: string}} [options]
 * @returns {HTMLElementTagNameMap[K]}
 */
function heading(tag, children, options = {}) {
  return el(tag, { ...options, attrs: { tabindex: "-1" } }, children);
}

/**
 * Replace the content of a container.
 * @param {HTMLElement} container
 * @param {Child[]} children
 */
function fill(container, children) {
  /** @type {(Node | string)[]} */
  const nodes = [];
  for (const child of children) {
    if (child !== null && child !== undefined && child !== false) nodes.push(child);
  }
  container.replaceChildren(...nodes);
}

/**
 * The «?» of a guess, with its meaning for screen readers.
 * @returns {HTMLElement}
 */
function guessMark() {
  return el("span", { className: "guess", title: TEXT.guessTitle }, [
    el("span", { attrs: { "aria-hidden": "true" } }, [TEXT.guess]),
    el("span", { className: "visually-hidden" }, [TEXT.guessSpoken]),
  ]);
}

// --- Pieces ---

/**
 * ` — short; short`, or nothing.
 * @param {string[]} shorts
 * @returns {Child[]}
 */
function dash(shorts) {
  return shorts.length ? [" — ", shorts.join("; ")] : [];
}

/**
 * ` (short; short)`, or "".
 * @param {string[]} shorts
 * @returns {string}
 */
function inParentheses(shorts) {
  return shorts.length ? ` (${shorts.join("; ")})` : "";
}

/**
 * `form — short; short` as a list item.
 * @param {Index} index
 * @param {WordHit} hit
 * @returns {HTMLLIElement}
 */
function hitItem(index, hit) {
  return el("li", {}, [wordLink(index, hit.form), ...dash(hit.shorts)]);
}

/**
 * `form — meaning; meaning` as a list item, each meaning in full, as on the card.
 * @param {Index} index
 * @param {string} form
 * @param {number[]} [meanings] Numbers of the meanings to show; all by default.
 * @returns {HTMLLIElement}
 */
function fullItem(index, form, meanings) {
  const all = index.words.get(form)?.meanings ?? [];
  const shown = meanings ? meanings.map((m) => all[m]) : all;
  return el("li", {}, [
    wordLink(index, form),
    ...shown.flatMap((m, k) => [k ? "; " : " — ", ...runNodes(m.uk)]),
  ]);
}

/**
 * A meaning or a note as text with links for its Huli words.
 * @param {Run[]} runs
 * @returns {Child[]}
 */
function runNodes(runs) {
  return runs.map((run) =>
    "w" in run ? el("a", { href: wordHref(normalize(run.w)), lang: HULI }, [run.w]) : run.t,
  );
}

/**
 * A link for a Huli token: to its card with its short meanings as a hint when
 * it is a dictionary form, otherwise to search, which takes it apart.
 * @param {Index} index
 * @param {string} token Normalized token.
 * @param {Child[]} children
 * @returns {HTMLAnchorElement}
 */
function tokenLink(index, token, children) {
  const hit = wordHit(index, token);
  if (!hit) return el("a", { href: formatHash({ kind: "query", query: token }) }, children);
  return el("a", { href: wordHref(token), title: hit.shorts.join("; ") }, children);
}

/**
 * Huli text with each word a link (see `tokenLink`) and the given words marked;
 * spaces and punctuation stay as written.
 * @param {Index} index
 * @param {string} text
 * @param {Set<string>} terms Normalized tokens to mark.
 * @returns {HTMLSpanElement}
 */
function linkedHuli(index, text, terms) {
  const parts = splitWords(text).map(({ text: piece, token }) => {
    if (token === null) return piece;
    return tokenLink(index, token, [terms.has(token) ? el("mark", {}, [piece]) : piece]);
  });
  return el("span", { lang: HULI, className: "huli" }, parts);
}

/**
 * A list showing its first `shown` items, then a «ще N» button that adds
 * the rest in place and moves focus to the first of them.
 * @template T
 * @param {HTMLElement} list An empty <ul> or <ol>.
 * @param {T[]} items
 * @param {number} shown
 * @param {(item: T) => HTMLLIElement} render
 * @param {(n: number) => string} label Accessible name of the button.
 * @returns {HTMLElement}
 */
function revealList(list, items, shown, render, label) {
  list.append(...items.slice(0, shown).map(render));
  if (items.length <= shown) return list;
  const rest = items.slice(shown);
  const button = el("button", { className: "more", attrs: { type: "button" } }, [
    TEXT.more(rest.length),
  ]);
  button.setAttribute("aria-label", label(rest.length));
  button.addEventListener("click", () => {
    const added = rest.map(render);
    list.append(...added);
    button.remove();
    added[0].tabIndex = -1; // keep the keyboard where the new items start
    added[0].focus();
  });
  return el("div", {}, [list, button]);
}

/**
 * Sentences: the first `shown`, then a button for the rest.
 * @param {Index} index
 * @param {SentenceHit[]} hits
 * @param {Iterable<string>} terms Normalized tokens to mark.
 * @param {number} shown
 * @returns {HTMLElement}
 */
function sentenceList(index, hits, terms, shown) {
  const wanted = new Set(terms);
  /** @param {SentenceHit} hit */
  const item = (hit) =>
    el("li", {}, [
      linkedHuli(index, hit.sentence.huli, wanted),
      " — ",
      hit.sentence.uk,
      " ",
      el("small", {}, [sectionLink(hit.sentence.section)]),
    ]);
  return revealList(el("ul", { className: "sentences" }), hits, shown, item, TEXT.moreSentences);
}

/**
 * Forms: the first `shown`, then a button for the rest.
 * @param {Index} index
 * @param {WordHit[]} hits
 * @param {number} shown
 * @returns {HTMLElement}
 */
function hitList(index, hits, shown) {
  /** @param {WordHit} hit */
  const item = (hit) => hitItem(index, hit);
  return revealList(el("ul", { className: "hits" }), hits, shown, item, TEXT.moreWords);
}

/**
 * `dubataipin = duba (лежати) + -tai + -pin`, then each known step:
 * `dubatai (сонний) + -pin`.
 * @param {Index} index
 * @param {Decomposition} d
 * @returns {HTMLElement}
 */
function decompositionView(index, d) {
  const whole = d.steps[d.steps.length - 1].form;
  const lines = [
    el("li", {}, [
      el("span", { lang: HULI }, [spellingOf(index, whole)]),
      " = ",
      wordLink(index, d.base.form),
      inParentheses(d.base.shorts),
      ...d.suffixes.flatMap((s) => [" + ", partLink(index, s)]),
    ]),
  ];
  d.steps.slice(0, -1).forEach((step, k) => {
    if (!step.known) return;
    lines.push(
      el("li", {}, [
        wordLink(index, step.form),
        inParentheses(step.shorts),
        ...d.suffixes.slice(k + 1).flatMap((s) => [" + ", partLink(index, s)]),
      ]),
    );
  });
  return el("ul", { className: "decomposition" }, lines);
}

/**
 * `du (2) + dek (10)`.
 * @param {Index} index
 * @param {WordHit[]} parts
 * @returns {Child[]}
 */
function compoundParts(index, parts) {
  return joined(
    parts.map((p) => el("span", {}, [wordLink(index, p.form), inParentheses(p.shorts)])),
    " + ",
  );
}

/**
 * A captioned group of results.
 * @param {string} caption
 * @param {Child[]} content
 * @returns {HTMLElement}
 */
function group(caption, content) {
  return el("section", { className: "group" }, [el("h2", {}, [caption]), ...content]);
}

// --- Results ---

/**
 * Render a search result; return its (visually hidden) heading for focus.
 * @param {HTMLElement} container
 * @param {Index} index
 * @param {SearchResult} result
 * @returns {HTMLElement}
 */
export function renderResult(container, index, result) {
  const title = heading("h1", [TEXT.results(result.query)], { className: "visually-hidden" });
  /** @type {Child[]} */
  const content = [title];
  const has = (/** @type {string} */ id) => result.layers.some((l) => l.id === id);
  if (result.mode === "word" && !has("exact") && !has("suffix")) {
    content.push(sentenceWithWord(TEXT.notFound(result.terms[0]), HULI));
  }
  if (result.mode === "meaning" && result.layers.length === 0) {
    content.push(sentenceWithWord(TEXT.nothingFor(result.query)));
  }
  if (result.mode === "meaning") content.push(numbersNote(index, result));
  if (result.gloss.length) {
    content.push(group(TEXT.gloss, [glossView(index, result.gloss), numbersNote(index, result)]));
  }
  for (const layer of result.layers) content.push(layerView(index, result, layer));
  const empty =
    result.layers.length === 0 &&
    result.gloss.every((g) => g.form === null && g.parts.length === 0);
  if (empty) content.push(el("p", {}, [el("a", { href: "#" }, [TEXT.browse])]));
  fill(container, content);
  return title;
}

/**
 * `Як складають числа: 10a. Числа` for a compound number, or nothing.
 * @param {Index} index
 * @param {SearchResult} result
 * @returns {Child}
 */
function numbersNote(index, { numbers }) {
  return numbers && el("p", {}, [`${TEXT.numbers}: `, sectionTitled(index, numbers)]);
}

/**
 * @param {Index} index
 * @param {SearchResult} result
 * @param {Layer} layer
 * @returns {HTMLElement}
 */
function layerView(index, result, layer) {
  switch (layer.id) {
    case "decomposition": {
      const caption = layer.hits[0].alsoReads ? TEXT.layers.alsoReads : TEXT.layers.decomposition;
      return group(
        caption,
        layer.hits.map((d) => decompositionView(index, d)),
      );
    }
    case "near":
      return group(
        TEXT.layers.near,
        layer.hits.map((d) => decompositionView(index, d)),
      );
    case "compound": {
      /** @param {Compound} hit */
      const item = (hit) => el("li", {}, compoundParts(index, hit.parts));
      const list = el("ul", { className: "hits" });
      return group(TEXT.layers.compound, [
        revealList(list, layer.hits, layer.shown, item, TEXT.moreWords),
        numbersNote(index, result),
      ]);
    }
    case "exact":
      return group(TEXT.layers.exact, [
        el(
          "ul",
          { className: "hits" },
          layer.hits.map((hit) => fullItem(index, hit.form)),
        ),
      ]);
    case "uk-meaning": {
      /** @param {MeaningHit} hit */
      const item = (hit) => fullItem(index, hit.form, hit.meanings);
      const list = el("ul", { className: "hits" });
      return group(TEXT.layers["uk-meaning"], [
        revealList(list, layer.hits, layer.shown, item, TEXT.moreWords),
      ]);
    }
    case "sentences":
      return group(TEXT.layers.sentences, [
        sentenceList(index, layer.hits, result.terms, layer.shown),
      ]);
    default:
      return group(TEXT.layers[layer.id], [hitList(index, layer.hits, layer.shown)]);
  }
}

/**
 * What a glosser row found: `dubatai + -pin — сонний`, `du (2) + dek (10) ?`.
 * In `compact` form the meaning goes in parentheses.
 * @param {Index} index
 * @param {GlossItem} row
 * @param {boolean} compact
 * @returns {Child[]}
 */
function glossFound(index, row, compact) {
  const meaning = compact ? [inParentheses(row.shorts)] : dash(row.shorts);
  if (row.match === "compound") return [...compoundParts(index, row.parts), guessMark()];
  if (row.form === null) return [el("span", { lang: HULI, className: "said" }, [row.text])];
  const guess = row.match === "similar" || row.match === "near" ? guessMark() : null;
  const suffixes = row.suffixes.flatMap((s) => [" + ", partLink(index, s)]);
  return [wordLink(index, row.form), guess, ...suffixes, ...meaning];
}

/**
 * Glosser rows: `word → form — short`; a guess is marked «?»; a phrase also
 * shows its words one by one.
 * @param {Index} index
 * @param {GlossItem[]} rows
 * @returns {HTMLElement}
 */
function glossView(index, rows) {
  const items = rows.map((row) => {
    const said = el("span", { lang: HULI, className: "said" }, [row.text]);
    if (row.match === "none") {
      return el("li", { className: "gloss-none" }, [said, " — ", TEXT.glossNone]);
    }
    const direct = row.match === "exact" || row.match === "phrase";
    const found = glossFound(index, row, false);
    const line = direct ? found : [said, " → ", ...found];
    const alternative = row.alternative.length
      ? el("div", { className: "gloss-alt" }, [
          TEXT.glossOr,
          ...joined(
            row.alternative.map((a) => el("span", {}, glossFound(index, a, true))),
            " + ",
          ),
        ])
      : null;
    return el("li", {}, [...line, alternative]);
  });
  return el("ul", { className: "gloss" }, items);
}

// --- Word and suffix cards ---

/**
 * Render the card of a form (or of a suffix); return its heading for focus.
 * @param {HTMLElement} container
 * @param {Index} index
 * @param {string} form Normalized form.
 * @returns {HTMLElement}
 */
export function renderWord(container, index, form) {
  const word = index.words.get(form);
  const suffix = suffixOf(index, form);
  const title = heading("h1", [spellingOf(index, form)], { lang: HULI });
  if (!word && !suffix) {
    fill(container, [
      title,
      sentenceWithWord(TEXT.unknownWord(form), HULI),
      el("p", {}, [
        el("a", { href: formatHash({ kind: "query", query: form }) }, [TEXT.searchFor(form)]),
      ]),
    ]);
    return title;
  }
  /** @type {Child[]} */
  const content = [title];
  if (word) content.push(...wordCard(index, word));
  if (suffix) {
    content.push(
      suffix.section
        ? el("p", {}, [`${TEXT.suffixSection}: `, sectionTitled(index, suffix.section)])
        : null,
      suffixWordsView(index, suffix.form),
    );
  }
  if (!word) content.push(...sentencesSection(index, form));
  fill(container, content);
  return title;
}

/**
 * A titled list of forms, or nothing when there are none.
 * @param {Index} index
 * @param {string} caption
 * @param {string[]} forms
 * @returns {Child}
 */
function formsSection(index, caption, forms) {
  if (!forms.length) return null;
  const hits = forms.map((f) => wordHit(index, f) ?? { form: f, shorts: [] });
  return el("section", {}, [el("h2", {}, [caption]), hitList(index, hits, hits.length)]);
}

/**
 * @param {Index} index
 * @param {Word} word
 * @returns {Child[]}
 */
function wordCard(index, word) {
  const isPhrase = word.form.includes(" ");
  /** @type {Child[]} */
  const pronunciation = [];
  if (word.reading) {
    const parts = readingParts(word.reading, word.spelling).map((p) =>
      p.marked ? el("strong", { className: "stress" }, [p.text]) : p.text,
    );
    pronunciation.push(el("span", { lang: HULI, className: "reading" }, parts));
  } else if (!isPhrase) {
    pronunciation.push(el("span", { className: "no-stress" }, [TEXT.noStress]));
  }
  if (word.ipa) pronunciation.push(el("span", { className: "ipa" }, [`[${word.ipa}]`]));

  const notes = cardNotes(word);
  const meanings = el(
    "ol",
    { className: "meanings" },
    word.meanings.map((m, k) => {
      const note = notes.meanings[k];
      return el("li", {}, [
        el("span", {}, runNodes(m.uk)),
        note ? el("p", { className: "note" }, runNodes(note)) : null,
        el("small", { className: "meta" }, [
          sectionLink(m.section),
          m.theme ? ` · ${m.theme}` : "",
        ]),
      ]);
    }),
  );

  const mentions = mentionsOf(index, word.form);
  return [
    pronunciation.length
      ? el("p", { className: "pronunciation" }, joined(pronunciation, " "))
      : null,
    word.from
      ? el("p", { className: "formula" }, [`${TEXT.from}: `, ...formulaLinks(index, word.from)])
      : null,
    el("h2", {}, [TEXT.meanings]),
    meanings,
    familySection(index, word.form),
    formsSection(index, TEXT.phrases, phrasesWith(index, word.form)),
    mentions.length
      ? el("section", {}, [
          el("h2", {}, [TEXT.mentions]),
          el(
            "ul",
            { className: "inline" },
            mentions.map((id) => el("li", {}, [sectionTitled(index, id)])),
          ),
        ])
      : null,
    ...sentencesSection(index, word.form),
    notes.suffixes.length
      ? el("section", {}, [
          el("h2", {}, [TEXT.noSuffixes]),
          el(
            "ul",
            { className: "note" },
            notes.suffixes.map((reason) => el("li", {}, runNodes(reason))),
          ),
        ])
      : null,
  ];
}

/**
 * The family of a form: a tree from each root down, the form itself in bold,
 * then look-alikes with no formula in `from`. Nothing when it has neither
 * relatives nor look-alikes.
 * @param {Index} index
 * @param {string} form
 * @returns {Child}
 */
function familySection(index, form) {
  const { tree, similar } = family(index, form);
  const alone = tree.length === 1 && tree[0].children.length === 0;
  if (alone && !similar.length) return null;
  return el("section", { className: "family" }, [
    el("h2", {}, [TEXT.family]),
    alone
      ? null
      : el(
          "ul",
          { className: "tree" },
          tree.map((node) => familyItem(index, node)),
        ),
    similar.length ? el("h3", {}, [TEXT.familySimilar]) : null,
    similar.length ? hitList(index, similar, similar.length) : null,
  ]);
}

/**
 * `stulkano (stul + -kano) — стілець`, with the words made from it below.
 * @param {Index} index
 * @param {FamilyNode} node
 * @returns {HTMLLIElement}
 */
function familyItem(index, node) {
  const name = node.current
    ? el("strong", { lang: HULI, attrs: { "aria-current": "true" } }, [
        spellingOf(index, node.form),
      ])
    : wordLink(index, node.form);
  return el("li", {}, [
    name,
    node.from ? " (" : null,
    ...(node.from ? formulaLinks(index, node.from) : []),
    node.from ? ")" : null,
    ...dash(node.shorts),
    node.children.length
      ? el(
          "ul",
          {},
          node.children.map((c) => familyItem(index, c)),
        )
      : null,
  ]);
}

/**
 * @param {Index} index
 * @param {string} form
 * @returns {Child[]}
 */
function sentencesSection(index, form) {
  const hits = sentencesWith(index, form);
  if (!hits.length) return [];
  return [
    el("section", {}, [
      el("h2", {}, [TEXT.sentencesTitle]),
      sentenceList(index, hits, tokenize(form), CARD_SENTENCES),
    ]),
  ];
}

/**
 * @param {Index} index
 * @param {string} suffix
 * @returns {HTMLElement}
 */
function suffixWordsView(index, suffix) {
  const forms = suffixWords(index, suffix);
  const body = forms.length
    ? hitList(
        index,
        forms.map((f) => /** @type {WordHit} */ (wordHit(index, f))),
        forms.length,
      )
    : el("p", {}, [TEXT.noSuffixWords]);
  return el("section", {}, [el("h2", {}, [TEXT.suffixWords]), body]);
}

/**
 * A link to a section with its title: `11c. Словотвір, стан: -tai`.
 * @param {Index} index
 * @param {string} id
 * @returns {HTMLAnchorElement}
 */
function sectionTitled(index, id) {
  const nav = sectionNav(index, id);
  return sectionLink(id, nav ? titleOf(nav.section) : TEXT.section(id));
}

/**
 * A section's title with its number, as its own file numbers it: `11c. Словотвір, стан: -tai`,
 * `5. Наголос` (p5).
 * @param {SectionInfo} section
 * @returns {string}
 */
function numberedTitle(section) {
  const number = section.file === "pronunciation" ? section.id.slice(1) : section.id;
  return /^\d/.test(number) ? `${number}. ${section.title}` : section.title;
}

/**
 * A section's title wherever the file is not clear from the place:
 * `11c. Словотвір, стан: -tai`, `Вимова й письмо, 5. Наголос`.
 * @param {SectionInfo} section
 * @returns {string}
 */
function titleOf(section) {
  const title = numberedTitle(section);
  return section.file === "pronunciation" ? `${TEXT.pronunciation}, ${title}` : title;
}

// --- Sections ---

/**
 * The part of the Trusted Types API the page uses (window.trustedTypes).
 * @typedef {object} TrustedTypesFactory
 * @property {(name: string, rules: {createHTML: (html: string) => string}) =>
 *   {createHTML: (html: string) => unknown}} createPolicy
 */

/** @type {{createHTML: (html: string) => unknown} | null | undefined} */
let sectionsPolicy;

/**
 * The value to assign to innerHTML: a TrustedHTML from the `sections` policy
 * the CSP allows, or the string itself where Trusted Types are not supported.
 * @param {string} html
 * @returns {string}
 */
function sectionMarkup(html) {
  if (sectionsPolicy === undefined) {
    const factory = /** @type {{trustedTypes?: TrustedTypesFactory}} */ (
      /** @type {unknown} */ (globalThis)
    ).trustedTypes;
    // The policy passes the HTML through: it is ours (see renderSection). A
    // policy is created once; the CSP allows only this name.
    sectionsPolicy = factory ? factory.createPolicy("sections", { createHTML: (s) => s }) : null;
  }
  return /** @type {string} */ (sectionsPolicy ? sectionsPolicy.createHTML(html) : html);
}

/**
 * Inside the page h1, a section's own h2 is dropped and its subheadings move
 * one level up (h3 -> h2 …), so that no level is skipped.
 * @param {HTMLElement} reference
 */
function fitHeadings(reference) {
  const own = reference.firstElementChild;
  if (!own || own.tagName !== "H2") return;
  own.remove();
  for (const old of reference.querySelectorAll("h3, h4, h5, h6")) {
    const level = Number(old.tagName.slice(1)) - 1;
    const tag = /** @type {"h2" | "h3" | "h4" | "h5"} */ (`h${level}`);
    const replacement = document.createElement(tag);
    replacement.append(...old.childNodes);
    old.replaceWith(replacement);
  }
}

/**
 * @typedef {{status: "loading"} | {status: "error", retry: () => void}
 *   | {status: "ready", html: string | undefined}} SectionState
 */

/**
 * Render a section of the reference. Returns its heading for focus, and the
 * retry button of the error state.
 * @param {HTMLElement} container
 * @param {Index} index
 * @param {string} id
 * @param {SectionState} state
 * @returns {{heading: HTMLElement, retry: HTMLButtonElement | null}}
 */
export function renderSection(container, index, id, state) {
  const nav = sectionNav(index, id);
  if (!nav) {
    const title = heading("h1", [TEXT.unknownSection(id)]);
    fill(container, [title, el("p", {}, [el("a", { href: "#" }, [TEXT.browse])])]);
    return { heading: title, retry: null };
  }
  const title = heading("h1", [titleOf(nav.section)]);
  const href = sourceHref(index.data.source, nav.section.anchor, nav.section.file);
  const github = isHttps(href)
    ? el(
        "a",
        {
          className: "external",
          href,
          attrs: { target: "_blank", rel: "noopener" },
          title: SECTION_FILES[nav.section.file],
        },
        [TEXT.github],
      )
    : null;
  /** @type {Child} */
  let body;
  /** @type {HTMLButtonElement | null} */
  let retry = null;
  if (state.status === "loading") {
    body = el("p", { className: "notice" }, [TEXT.loadingSection]);
  } else if (state.status === "error" || state.html === undefined) {
    if (state.status === "error") {
      retry = el("button", { attrs: { type: "button" } }, [TEXT.retry]);
      retry.addEventListener("click", state.retry);
    }
    body = el("div", { className: "notice", attrs: { role: "alert" } }, [
      el("p", {}, [TEXT.sectionError]),
      retry,
    ]);
  } else {
    const reference = el("div", { className: "reference" });
    body = reference;
    // Safe: sections.json is written by our own converter (huli_dict/markdown.py),
    // which escapes all text, emits only a fixed set of tags and attributes, and
    // keeps link targets to http(s), `#` and relative addresses. It comes from
    // the same origin as this script; nothing in it comes from the visitor.
    reference.innerHTML = sectionMarkup(state.html);
    fitHeadings(reference);
  }
  const neighbours = el(
    "nav",
    { className: "neighbours", attrs: { "aria-label": TEXT.sectionNav } },
    [
      nav.previous
        ? el("a", { href: sectionHref(nav.previous.id), attrs: { rel: "prev" } }, [
            `← ${numberedTitle(nav.previous)}`,
          ])
        : null,
      nav.next
        ? el("a", { href: sectionHref(nav.next.id), attrs: { rel: "next" } }, [
            `${numberedTitle(nav.next)} →`,
          ])
        : null,
    ],
  );
  fill(container, [title, github ? el("p", {}, [github]) : null, body, neighbours]);
  return { heading: title, retry };
}

// --- Home ---

/**
 * The way into the language: grammar, pronunciation, particles, suffixes and
 * the vocabulary by theme, each a <details>; only the grammar starts open.
 * @param {HTMLElement} container
 * @param {Index} index
 * @returns {HTMLElement}
 */
export function renderHome(container, index) {
  const home = homeModel(index, TEXT.unthemed);
  const rules = home.grammar.reduce((n, g) => n + 1 + g.subsections.length, 0);
  const suffixCount = home.suffixes.reduce((n, g) => n + g.suffixes.length, 0);
  const title = heading("h1", [TEXT.home]);
  fill(container, [
    title,
    homeBlock(TEXT.grammar, TEXT.sectionCount(rules), true, [
      el("ul", { className: "toc" }, home.grammar.map(groupItem)),
    ]),
    home.pronunciation.length
      ? homeBlock(TEXT.pronunciation, null, false, [
          el(
            "ul",
            { className: "toc" },
            home.pronunciation.map((s) => el("li", {}, [tocLink(s)])),
          ),
        ])
      : null,
    home.particles.length
      ? homeBlock(TEXT.particles, String(home.particles.length), false, [
          el(
            "ul",
            { className: "hits" },
            home.particles.map((hit) => hitItem(index, hit)),
          ),
        ])
      : null,
    suffixCount
      ? homeBlock(
          TEXT.suffixes,
          String(suffixCount),
          false,
          home.suffixes.map((g) =>
            el("section", { className: "suffix-group" }, [
              el("h3", {}, [g.name]),
              el(
                "ul",
                { className: "hits" },
                g.suffixes.map((s) =>
                  el("li", {}, [
                    wordLink(index, s.form),
                    ...(s.section ? [" — ", sectionLink(s.section.id)] : []),
                  ]),
                ),
              ),
            ]),
          ),
        )
      : null,
    homeBlock(
      TEXT.themes,
      null,
      false,
      home.themes.map(([name, forms]) =>
        el("details", { className: "theme" }, [
          el("summary", {}, [
            `${name} `,
            el("span", { className: "count" }, [`(${forms.length})`]),
          ]),
          el(
            "ul",
            { className: "hits" },
            forms.map((f) => hitItem(index, wordHit(index, f) ?? { form: f, shorts: [] })),
          ),
        ]),
      ),
    ),
  ]);
  return title;
}

/**
 * A block of the home page: a <details> whose summary is an h2 with a count.
 * @param {string} caption
 * @param {string | null} count
 * @param {boolean} open
 * @param {Child[]} content
 * @returns {HTMLDetailsElement}
 */
function homeBlock(caption, count, open, content) {
  const block = el("details", { className: "block" }, [
    el("summary", {}, [
      el("h2", {}, [caption, count ? el("span", { className: "count" }, [` (${count})`]) : null]),
    ]),
    ...content,
  ]);
  block.open = open;
  return block;
}

/**
 * A numbered section with its lettered subsections indented below.
 * @param {SectionGroup} group
 * @returns {HTMLLIElement}
 */
function groupItem(group) {
  return el("li", {}, [
    tocLink(group.section),
    group.subsections.length
      ? el(
          "ul",
          {},
          group.subsections.map((s) => el("li", {}, [tocLink(s)])),
        )
      : null,
  ]);
}

/**
 * @param {SectionInfo} section
 * @returns {HTMLAnchorElement}
 */
function tocLink(section) {
  return sectionLink(section.id, numberedTitle(section));
}

// --- Page states ---

/**
 * Status line text for a result.
 * @param {{words: number, sentences: number}} found
 * @returns {string}
 */
export function statusText(found) {
  return TEXT.found(found.words, found.sentences);
}

/**
 * A message in place of the page, with an optional button; an `alert` is
 * announced at once. Returns the button.
 * @param {HTMLElement} container
 * @param {string} message
 * @param {{label: string, action: () => void} | null} [button]
 * @param {boolean} [alert]
 * @returns {HTMLButtonElement | null}
 */
export function renderMessage(container, message, button = null, alert = false) {
  /** @type {HTMLButtonElement | null} */
  let control = null;
  if (button) {
    control = el("button", { attrs: { type: "button" } }, [button.label]);
    control.addEventListener("click", button.action);
  }
  /** @type {Record<string, string>} */
  const attrs = alert ? { role: "alert" } : {};
  fill(container, [el("div", { className: "notice", attrs }, [el("p", {}, [message]), control])]);
  return control;
}
