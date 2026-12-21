// @ts-check
// Ukrainian morphology for the search by meaning (pure): endings, stems, how two
// stems relate, irregular forms and number words. Ukrainian to Ukrainian only:
// nothing here knows Huli.

import { isDigits, osaDistance } from "./text.js";

/** Apostrophes, in every spelling: Ukrainian words are compared without them. */
const APOSTROPHES = /['\u2019\u02bc]/g;

/**
 * A Ukrainian word as search compares it: without apostrophes, so that
 * `память`, `пам'ять` and `пам’ять` are one word. Stems, irregular forms and
 * number words all start from this key.
 * @param {string} token A normalized token.
 * @returns {string}
 */
export function ukKey(token) {
  return token.replace(APOSTROPHES, "");
}

/**
 * Largest edit distance between a query word and a meaning word, compared
 * whole, by the query word's length: none under 4 letters, 1 for 4–6, 2 for
 * 7 or more.
 * @param {number} length
 * @returns {number}
 */
export function wordFuzzyLimit(length) {
  if (length < 4) return 0;
  return length <= 6 ? 1 : 2;
}

/**
 * Endings cut off a Ukrainian word to get its stem; longest first.
 * Case endings of nouns and adjectives, verb endings (infinitive, present,
 * past, imperative) and the final soft sign, so that `стілець` and `стільця`
 * give stems one letter apart.
 */
export const UK_ENDINGS = Object.freeze(
  // prettier-ignore
  [
    "увати",
    "ться", "тися", "ують", "ають",
    "ами", "ями", "ові", "ого", "ому", "ими", "ьми",
    "ати", "ити", "іти", "яти", "ить", "ать", "ять", "уть", "ють",
    "емо", "имо", "ємо", "ете", "ите", "єте", "уєш", "аєш", "аємо", "аєте",
    "ий", "ій", "им", "ім", "ей", "ів", "ою", "ею", "ах", "ях",
    "ти", "ть", "ся", "ом", "ям", "ої", "ми", "те", "ла", "ло", "ли",
    "еш", "иш", "єш", "ує", "ую", "ає", "аю",
    "у", "ю", "а", "я", "і", "и", "о", "е", "є", "ь",
  ].sort((a, b) => b.length - a.length),
);

/** Fewest letters a stem keeps. */
export const MIN_STEM = 2;

/** Words this long or shorter are never cut: `сто`, `ніч`, `час` are stems already. */
const WHOLE = 3;

/** Shortest stem that matches as the start of a longer one (`люди` ~ `людин`). */
export const MIN_PREFIX_STEM = 4;

/** Shortest stems compared with one letter of difference (`вечор` ~ `вечір`). */
export const MIN_FUZZY_STEM = 4;

/**
 * Stem of a normalized Ukrainian word: the longest ending of UK_ENDINGS cut
 * off, if at least MIN_STEM letters remain. Words of up to three letters stay whole.
 * @param {string} word
 * @returns {string}
 */
export function ukStem(word) {
  if (word.length <= WHOLE) return word;
  for (const ending of UK_ENDINGS) {
    if (word.endsWith(ending) && word.length - ending.length >= MIN_STEM) {
      return word.slice(0, -ending.length);
    }
  }
  return word;
}

/** Shortest stems compared through alternationKey. */
export const MIN_ALTERNATION_STEM = 3;

/**
 * A stem with the о/е ~ і alternation of a closed syllable undone: `ьо`
 * becomes `о`, then the last `і` becomes `о`. Forms of one word get one key:
 * кольор/колір -> колор, ноч/ніч -> ноч, вечор/вечір -> вечор, кон/кін -> кон.
 * @param {string} stem
 * @returns {string}
 */
export function alternationKey(stem) {
  const key = stem.replaceAll("ьо", "о");
  const at = key.lastIndexOf("і");
  return at < 0 ? key : key.slice(0, at) + "о" + key.slice(at + 1);
}

/**
 * How two stems relate, best first: `equal`; `alternate` (both of at least
 * MIN_ALTERNATION_STEM letters, equal after alternationKey); `prefix` (the
 * shorter, of at least MIN_PREFIX_STEM letters, starts the longer); `near`
 * (both of at least MIN_FUZZY_STEM letters, one edit apart: a changed,
 * missing or swapped letter, as in typos); or null.
 * @param {string} a
 * @param {string} b
 * @returns {"equal" | "alternate" | "prefix" | "near" | null}
 */
export function stemRelation(a, b) {
  if (a === b) return a.length >= MIN_STEM ? "equal" : null;
  if (
    Math.min(a.length, b.length) >= MIN_ALTERNATION_STEM &&
    alternationKey(a) === alternationKey(b)
  ) {
    return "alternate";
  }
  const [short, long] = a.length <= b.length ? [a, b] : [b, a];
  if (short.length >= MIN_PREFIX_STEM && long.startsWith(short)) return "prefix";
  if (short.length >= MIN_FUZZY_STEM && osaDistance(a, b, 1) <= 1) return "near";
  return null;
}

/**
 * @param {Record<string, string[]>} groups Dictionary form -> its irregular forms.
 * @returns {ReadonlyMap<string, readonly string[]>}
 */
function invert(groups) {
  /** @type {Map<string, string[]>} */
  const map = new Map();
  for (const [lemma, forms] of Object.entries(groups)) {
    for (const form of forms) {
      const list = map.get(ukKey(form)) ?? [];
      list.push(ukKey(lemma));
      map.set(ukKey(form), list);
    }
  }
  return map;
}

/**
 * Irregular Ukrainian forms that neither endings nor alternationKey reach,
 * mapped to the dictionary form a meaning would use (`мене` -> `я`, `друзі` -> `друг`).
 * A form may have several (`їм` is `їсти` or `вони`). Keys and values are
 * normalized and without apostrophes (ukKey). Written as lemma -> forms, read through
 * a Map, so that no query word reaches an object prototype.
 */
export const UK_LEMMAS = invert({
  я: ["мене", "мені", "мною"],
  ти: ["тебе", "тобі", "тобою"],
  він: ["його", "йому", "ним"],
  вона: ["її", "їй", "нею"],
  ми: ["нас", "нам", "нами"],
  ви: ["вас", "вам", "вами"],
  вони: ["їх", "їм", "ними"],
  йти: ["йду", "йдеш", "йде", "йдемо", "йдете", "йдуть", "іду", "ідеш", "іде", "ідемо", "ідуть"],
  їсти: ["їм", "їси", "їсть", "їмо", "їсте", "їдять"],
  пити: ["п'ю", "п'єш", "п'є", "п'ємо", "п'єте", "п'ють"],
  хотіти: ["хочу", "хочеш", "хоче", "хочемо", "хочете", "хочуть"],
  могти: ["можу", "можеш", "може", "можемо", "можете", "можуть"],
  плакати: ["плачу", "плачеш", "плаче", "плачемо", "плачуть"],
  сидіти: ["сиджу"],
  чути: ["чую", "чуєш", "чує", "чуємо", "чують"],
  мати: ["маю", "маєш", "має", "маємо", "мають"],
  жити: ["живу", "живеш", "живе", "живемо", "живуть"],
  людина: ["люди", "людей", "людям", "людьми", "людях"],
  друг: ["друзі", "друзів", "друзям", "друзями", "друзях"],
  день: ["дня", "днів", "дні", "дню", "днем", "днями"],
  ніч: ["ніччю"],
});

/**
 * Dictionary forms of an irregular word, without the word itself; [] if none.
 * @param {string} token A normalized word.
 * @returns {readonly string[]}
 */
export function lemmas(token) {
  return UK_LEMMAS.get(ukKey(token)) ?? [];
}

/** Number words (keys as ukKey gives them) and the digits a meaning writes them with. */
export const UK_NUMERALS = /** @type {ReadonlyMap<string, string>} */ (
  new Map(
    /** @type {[string, string][]} */ ([
      ["нуль", "0"],
      ["один", "1"],
      ["одна", "1"],
      ["одне", "1"],
      ["два", "2"],
      ["дві", "2"],
      ["три", "3"],
      ["чотири", "4"],
      ["п'ять", "5"],
      ["шість", "6"],
      ["сім", "7"],
      ["вісім", "8"],
      ["дев'ять", "9"],
      ["десять", "10"],
      ["сто", "100"],
      ["тисяча", "1000"],
    ]).map(([word, digits]) => [ukKey(word), digits]),
  )
);

/**
 * The same number written the other way: the digits of a number word, or
 * the words of the digits; [] for other tokens.
 * @param {string} token A normalized token.
 * @returns {string[]}
 */
export function numberVariants(token) {
  if (isDigits(token)) {
    return [...UK_NUMERALS].filter(([, digits]) => digits === token).map(([word]) => word);
  }
  const digits = UK_NUMERALS.get(ukKey(token));
  return digits === undefined ? [] : [digits];
}
