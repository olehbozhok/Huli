// @ts-check
// Ukrainian morphology for the search by meaning (pure): endings, stems, how two
// stems relate, irregular forms, verb prefixes and number words. Ukrainian to Ukrainian only:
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
 * Every start with every end: `cross(["а"], ["ти", "в"])` is `["ати", "ав"]`.
 * @param {string[]} starts
 * @param {string[]} ends
 * @returns {string[]}
 */
function cross(starts, ends) {
  return starts.flatMap((start) => ends.map((end) => start + end));
}

/** Ends of the present tense after a vowel: чита-ю, чита-єш, збира-єть(ся). */
const PRESENT = ["ю", "єш", "є", "ємо", "єте", "ють", "єть"];

/** Ends of the infinitive and the past tense after a vowel: чита-ти, чита-в, чита-ла. */
const PAST = ["ти", "в", "ла", "ло", "ли"];

/** Endings only verbs have (nouns have `-ів`, `-у` and `-и` as well). */
// prettier-ignore
const VERB_ENDINGS = [
  ...cross(["ува", "юва"], [...PRESENT, ...PAST]),
  ...cross(["у", "ю"], [...PRESENT, "й", "йте"]),
  ...cross(["а", "я"], [...PRESENT, ...PAST, "й", "йте"]),
  ...cross(["и", "і"], PAST).filter((ending) => ending !== "ів"),
  "ить", "ать", "ять", "уть", "емо", "имо", "ете", "ите", "еш", "иш",
  ...PRESENT.filter((ending) => ending !== "ю" && ending !== "є"), "ть", "ти",
];

/**
 * Endings cut off a Ukrainian word to get its stem; longest first: those of
 * verbs, the case endings of nouns and adjectives and the final soft sign, so
 * that `стілець` and `стільця` give stems one letter apart. The reflexive `ся`
 * is cut before them (ukStem).
 */
export const UK_ENDINGS = Object.freeze(
  // prettier-ignore
  [
    ...VERB_ENDINGS,
    "ами", "ями", "ові", "ого", "ому", "ими", "ьми",
    "ий", "ій", "им", "ім", "ів", "ей", "ою", "ею", "ах", "ях",
    "ом", "ем", "єм", "ам", "ям", "ої", "ми", "те", "ла", "ло", "ли",
    "у", "ю", "а", "я", "і", "и", "о", "е", "є", "ь",
  ].sort((a, b) => b.length - a.length),
);

const VERBAL = new Set(VERB_ENDINGS);

/** The reflexive particle at the end of a verb, cut before its ending. */
const REFLEXIVE = "ся";

/** Fewest letters a stem keeps. */
export const MIN_STEM = 2;

/** Words this long or shorter are never cut: `сто`, `ніч`, `час` are stems already. */
const WHOLE = 3;

/**
 * Shortest stem that equals another as evidence of one word: `мати` is not
 * `мало`. Forms of the verbs with shorter stems (`знати`, `пити`) are in UK_LEMMAS.
 */
export const MIN_EQUAL_STEM = 3;

/** Shortest stem that matches as the start of a longer one (`люди` ~ `людин`). */
export const MIN_PREFIX_STEM = 4;

/** Shortest stems compared with one letter of difference (`вечор` ~ `вечір`). */
export const MIN_FUZZY_STEM = 4;

/**
 * @param {string} word
 * @returns {string}
 */
function withoutReflexive(word) {
  return word.endsWith(REFLEXIVE) ? word.slice(0, -REFLEXIVE.length) : word;
}

/**
 * The longest ending that leaves a stem of MIN_STEM letters, or "".
 * @param {string} body A word without `ся`.
 * @returns {string}
 */
function endingOf(body) {
  const fits = (/** @type {string} */ e) => body.length - e.length >= MIN_STEM && body.endsWith(e);
  return UK_ENDINGS.find(fits) ?? "";
}

/**
 * Whether a word can only be a verb by its ending: `жартую` is, `жарт` and
 * `бачу` are not.
 * @param {string} word
 * @returns {boolean}
 */
export function isVerbForm(word) {
  return word.length > WHOLE && VERBAL.has(endingOf(withoutReflexive(word)));
}

/**
 * Stem of a normalized Ukrainian word: the reflexive `ся`, then the longest
 * ending of UK_ENDINGS cut off, if at least MIN_STEM letters remain. Words of
 * up to three letters stay whole.
 * @param {string} word
 * @returns {string}
 */
export function ukStem(word) {
  if (word.length <= WHOLE) return word;
  const body = withoutReflexive(word);
  return body.slice(0, body.length - endingOf(body).length);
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
 * How two stems relate, best first: `equal` (of at least MIN_EQUAL_STEM
 * letters); `alternate` (both of at least MIN_ALTERNATION_STEM letters, equal
 * after alternationKey); `prefix` (the shorter, of at least MIN_PREFIX_STEM
 * letters, starts the longer); `near` (both of at least MIN_FUZZY_STEM
 * letters, one edit apart: a changed, missing or swapped letter, as in typos);
 * or null.
 * @param {string} a
 * @param {string} b
 * @returns {"equal" | "alternate" | "prefix" | "near" | null}
 */
export function stemRelation(a, b) {
  if (a === b) return a.length >= MIN_EQUAL_STEM ? "equal" : null;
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
 * Ukrainian forms that neither endings nor alternationKey reach, mapped to the
 * dictionary form a meaning would use (`мене` -> `я`, `друзі` -> `друг`); for a
 * verb also its perfective partner (`забути` -> `забувати`).
 * A form may have several (`їм` is `їсти` or `вони`). Keys and values are
 * normalized and without apostrophes (ukKey). Written as lemma -> forms, read through
 * a Map, so that no query word reaches an object prototype.
 */
// prettier-ignore
export const UK_LEMMAS = invert({
  я: ["мене", "мені", "мною"],
  ти: ["тебе", "тобі", "тобою"],
  він: ["його", "йому", "ним", "нього", "ньому"],
  вона: ["її", "їй", "нею", "неї", "ній"],
  ми: ["нас", "нам", "нами"],
  ви: ["вас", "вам", "вами"],
  вони: ["їх", "їм", "ними", "них"],
  себе: ["собі", "собою"],
  це: ["цього", "цьому", "цим"],
  ця: ["цієї", "цій", "цю", "цією"],
  цей: ["ці", "цих", "цими"],
  усі: ["всі", "всіх", "усіх", "всім", "усім", "всіма"],
  усе: ["все", "всього", "весь", "увесь", "вся"],
  бути: [
    "є", "буду", "будеш", "буде", "будемо", "будете", "будуть", "був", "була", "було", "були",
    "будьте",
  ],
  йти: [
    "йду", "йдеш", "йде", "йдемо", "йдете", "йдуть", "йди", "йдіть", "йшов", "йшла", "йшло", "йшли",
    "іти", "іду", "ідеш", "іде", "ідемо", "ідете", "ідуть", "іди", "ідіть", "ішов", "ішла", "ішли",
    "піти", "піду", "підеш", "піде", "підемо", "підете", "підуть", "пішов", "пішла", "пішло", "пішли",
  ],
  ходити: ["ходжу"],
  їсти: ["їм", "їси", "їсть", "їмо", "їсте", "їдять", "їв", "їла", "їло", "їли", "їж", "їжте"],
  їжа: ["їжі", "їжу", "їжею"],
  пити: ["п'ю", "п'єш", "п'є", "п'ємо", "п'єте", "п'ють", "пив", "пила", "пили", "пий", "пийте"],
  хотіти: ["хочу", "хочеш", "хоче", "хочемо", "хочете", "хочуть"],
  могти: ["можу", "можеш", "може", "можемо", "можете", "можуть", "міг"],
  допомагати: [
    "допомогти", "допоможу", "допоможеш", "допоможе", "допоможемо", "допоможете", "допоможуть",
    "допоможи", "допоможіть", "допоміг", "допомогла", "допомогло", "допомогли",
  ],
  плакати: ["плачу", "плачеш", "плаче", "плачемо", "плачете", "плачуть", "плач", "плачте"],
  любити: ["люблю", "люблять"],
  цікавитися: ["цікавлюся", "цікавляться"],
  сидіти: ["сиджу"],
  сісти: ["сяду", "сядеш", "сяде", "сядемо", "сядете", "сядуть", "сядь", "сядьте", "сів", "сіла", "сіли"],
  рости: ["росту", "ростеш", "росте", "ростемо", "ростете", "ростуть", "ріс", "росла", "росло", "росли"],
  ставати: [
    "стати", "стану", "станеш", "стане", "станемо", "станете", "стануть", "стань", "станьте",
    "став", "стала", "стало", "стали",
  ],
  складати: ["скласти", "склав", "склала", "склало", "склали"],
  чути: ["чую", "чуєш", "чує", "чуємо", "чуєте", "чують", "чув", "чула", "чуло", "чули"],
  почути: ["почую", "почуєш", "почує", "почуємо", "почуєте", "почують", "почув", "почула", "почули"],
  мати: ["маю", "маєш", "має", "маємо", "маєте", "мають", "мав", "мала", "мали", "май"],
  знати: [
    "знаю", "знаєш", "знає", "знаємо", "знаєте", "знають", "знав", "знала", "знало", "знали", "знай",
    "знайте",
  ],
  діяти: ["дію", "дієш", "діє", "діємо", "дієте", "діють", "діяв", "діяла", "діяли"],
  спати: ["сплю", "спиш", "спить", "спимо", "спите", "сплять", "спав", "спала", "спали", "спи"],
  жити: ["живу", "живеш", "живе", "живемо", "живете", "живуть", "живи", "жив", "жила", "жили"],
  вживати: ["вжити", "вжив", "вжила", "вжили"],
  забувати: [
    "забути", "забуду", "забудеш", "забуде", "забудемо", "забудете", "забудуть", "забудь",
    "забудьте", "забув", "забула", "забуло", "забули",
  ],
  втрачати: ["втратити", "втрачу", "втратиш", "втратить", "втратять", "втратив", "втратила", "втратили"],
  опускатися: ["опуститися", "опущуся", "опуститься", "опустився", "опустилася", "опустилися"],
  вибачати: ["вибачити", "вибач", "вибачте", "вибачу", "вибачив", "вибачила", "вибачили"],
  прощати: [
    "простити", "прощу", "простив", "простила", "простили",
    "пробачити", "пробач", "пробачте", "пробачу", "пробачив", "пробачила", "пробачили",
  ],
  голова: ["голів"],
  готовий: ["готові"],
  дівчина: ["дівчата", "дівчат", "дівчатам", "дівчатами", "дівчатах"],
  "здоров'я": ["здоров'ю", "здоров'ям"],
  "ім'я": ["імені", "іменем", "імена", "імен", "іменам", "іменами", "іменах"],
  людина: ["люди", "людей", "людям", "людьми", "людях"],
  друг: ["друзі", "друзів", "друзям", "друзями", "друзях"],
  день: ["дня", "днів", "дні", "дню", "днем", "днями", "дням", "днях"],
  мама: ["мами"],
  мета: ["мети"],
  ніч: ["ніччю"],
  стан: ["стану"],
  який: ["яка", "яке", "які", "якого", "якому", "яким", "якій", "яку", "якою", "яких", "якими"],
  ранок: ["ранку", "ранком", "ранки", "ранків", "ранкам", "ранками", "ранках"],
});

/** Verb prefixes, with the variants before a cluster (`зі`, `піді`). */
// prettier-ignore
const PREFIXES = [
  "пере", "піді", "віді", "розі", "наді", "при", "про", "під", "від", "роз", "обі", "уві",
  "по", "за", "ви", "на", "до", "об", "зі", "з", "с", "у", "в",
];

/**
 * Regular forms far from their infinitive: the present of the verbs in `-авати`
 * (`стаю` -> `ставати`, `пізнаю` -> `пізнавати`) and the
 * future in `-тиму` (`бачитиму` -> `бачити`), with or without `ся`.
 * @type {readonly [RegExp, string][]}
 */
const LEMMA_RULES = [
  [
    new RegExp(`^((?:${PREFIXES.join("|")}|в?пі|ді)?(?:ста|да|зна))(?:${PRESENT.join("|")})(ся)?$`),
    "$1вати$2",
  ],
  [/^(.+ти)(?:му|меш|ме|мемо|мете|муть|меть)(ся)?$/, "$1$2"],
];

/**
 * Dictionary forms of a word, without the word itself: from UK_LEMMAS, else by
 * LEMMA_RULES; [] if none.
 * @param {string} token A normalized word.
 * @returns {readonly string[]}
 */
export function lemmas(token) {
  const key = ukKey(token);
  const known = UK_LEMMAS.get(key);
  if (known) return known;
  return LEMMA_RULES.filter(([form]) => form.test(key)).map(([form, to]) => key.replace(form, to));
}

/** Fewest letters left after a prefix: `їв` of `поїв`. */
const MIN_BARE = 2;

/** Ends no verb form has (`перемога`; but `бачила`). */
const NOT_VERB = /(?:[^л]а|ою|ом|ах)$/;

/**
 * A verb without its prefix, in every way it can be read (`побачити` ->
 * `бачити`). Whether the rest is a word is for the search to see.
 * @param {string} token A normalized word.
 * @returns {string[]}
 */
export function withoutPrefix(token) {
  const key = ukKey(token);
  if (NOT_VERB.test(key)) return [];
  return PREFIXES.filter((p) => key.startsWith(p) && key.length - p.length >= MIN_BARE).map((p) =>
    key.slice(p.length),
  );
}

/**
 * Whether a word has the form of an infinitive: `бачити`, `сміятися`.
 * @param {string} token
 * @returns {boolean}
 */
export function isInfinitive(token) {
  return /.ти(?:ся)?$/.test(token);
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
