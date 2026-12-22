// @ts-check
// Pure text helpers: normalization, tokens, look-alike letters, edit distance,
// highlighting. Ukrainian morphology is in uk.js.

/** Apostrophe variants and their canonical form (config.APOSTROPHES in huli_dict). */
export const APOSTROPHE = "'";
const APOSTROPHE_VARIANTS = /[\u2019\u02bc]/g;

/** Combining marks right after a Latin letter: diacritics to strip (й and ї stay). */
const LATIN_DIACRITICS = /([A-Za-z])[\u0300-\u036f]+/g;

/** A token: letters, digits and the apostrophe. */
const TOKEN = /[\p{L}\p{N}']+/gu;

const CYRILLIC = /\p{Script=Cyrillic}/u;
const DIGITS = /^\p{N}+$/u;

/**
 * Text as search compares it: trimmed, NFC, lowercase, one apostrophe,
 * Latin letters without diacritics.
 * @param {string} text
 * @returns {string}
 */
export function normalize(text) {
  return text
    .trim()
    .normalize("NFD")
    .replace(LATIN_DIACRITICS, "$1")
    .normalize("NFC")
    .toLowerCase()
    .replace(APOSTROPHE_VARIANTS, APOSTROPHE);
}

/**
 * Tokens of a text, normalized: runs of letters, digits and apostrophes,
 * without apostrophes at their ends. Punctuation, quotes and brackets are dropped.
 * @param {string} text
 * @returns {string[]}
 */
export function tokenize(text) {
  /** @type {string[]} */
  const tokens = [];
  for (const match of normalize(text).matchAll(TOKEN)) {
    const token = trimApostrophes(match[0]);
    if (token) tokens.push(token);
  }
  return tokens;
}

/** Punctuation that ends a clause: a fixed phrase never spans it. */
const CLAUSE_BREAK = /[.,;:!?…—–()[\]{}«»"“”„/\\|]+/u;

/**
 * Tokens of a text by clause: the text split at punctuation, empty clauses dropped.
 * @param {string} text
 * @returns {string[][]}
 */
export function clauses(text) {
  return normalize(text)
    .split(CLAUSE_BREAK)
    .map(tokenize)
    .filter((tokens) => tokens.length > 0);
}

/**
 * @param {string} token
 * @returns {string}
 */
function trimApostrophes(token) {
  let start = 0;
  let end = token.length;
  while (start < end && token[start] === APOSTROPHE) start++;
  while (end > start && token[end - 1] === APOSTROPHE) end--;
  return token.slice(start, end);
}

/**
 * True if the text has a Cyrillic letter.
 * @param {string} text
 * @returns {boolean}
 */
export function isCyrillic(text) {
  return CYRILLIC.test(text);
}

/**
 * True if the token is only digits.
 * @param {string} token
 * @returns {boolean}
 */
export function isDigits(token) {
  return DIGITS.test(token);
}

/**
 * Cyrillic letters that look like Latin ones, as they come out of a mixed
 * keyboard layout (`vіdі` with a Cyrillic `і`), and the Latin letters they stand for.
 */
// prettier-ignore
const LOOKALIKES = new Map(Object.entries({
  а: "a", е: "e", і: "i", о: "o", с: "c", р: "p", х: "x",
  у: "y", к: "k", м: "m", т: "t", н: "h", в: "b",
}));
const LATIN = /[a-z]/;

/**
 * A token that mixes Latin letters with Cyrillic look-alikes, in Latin;
 * any other token as it is (a Cyrillic word stays Cyrillic).
 * @param {string} token A normalized token.
 * @returns {string}
 */
export function fromLookalikes(token) {
  if (!LATIN.test(token) || !isCyrillic(token)) return token;
  let latin = "";
  for (const ch of token) {
    const mapped = isCyrillic(ch) ? LOOKALIKES.get(ch) : ch;
    if (mapped === undefined) return token;
    latin += mapped;
  }
  return latin;
}

/**
 * Optimal string alignment distance (Damerau–Levenshtein where a swapped
 * pair of neighbours costs 1 and no substring is edited twice).
 * Stops early: any distance above `limit` is returned as `limit + 1`.
 * @param {string} a
 * @param {string} b
 * @param {number} [limit]
 * @returns {number}
 */
export function osaDistance(a, b, limit = Infinity) {
  const over = limit + 1;
  if (Math.abs(a.length - b.length) > limit) return over;
  if (a === b) return 0;
  let before = new Array(b.length + 1).fill(0);
  let previous = Array.from({ length: b.length + 1 }, (_, j) => j);
  let current = new Array(b.length + 1).fill(0);
  for (let i = 1; i <= a.length; i++) {
    current[0] = i;
    let best = i;
    for (let j = 1; j <= b.length; j++) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      let value = Math.min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + cost);
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) {
        value = Math.min(value, before[j - 2] + 1);
      }
      current[j] = value;
      if (value < best) best = value;
    }
    if (best > limit) return over;
    [before, previous, current] = [previous, current, before];
  }
  const distance = previous[b.length];
  return distance > limit ? over : distance;
}

/** A token in text as written: also other apostrophes and combining marks. */
const RAW_TOKEN = /[\p{L}\p{M}\p{N}'\u2019\u02bc]+/gu;

/** A raw token split into apostrophes at its start, the word, apostrophes at its end. */
const RAW_WORD = /^(['\u2019\u02bc]*)(.*?)(['\u2019\u02bc]*)$/su;

/**
 * A piece of text, marked or not.
 * @typedef {{text: string, marked: boolean}} Part
 */

/**
 * A piece of text as written: a word with its normalized token, or the gap
 * between words (spaces, punctuation, quotes) with `token: null`.
 * @typedef {{text: string, token: string | null}} Piece
 */

/**
 * Split text into words and the gaps between them; joined, the pieces give
 * the text back. A word's token follows the rules of `tokenize`; apostrophes
 * at its ends belong to the gaps.
 * @param {string} text
 * @returns {Piece[]}
 */
export function splitWords(text) {
  /** @type {Piece[]} */
  const pieces = [];
  let gap = "";
  let position = 0;
  for (const match of text.matchAll(RAW_TOKEN)) {
    const start = match.index ?? 0;
    gap += text.slice(position, start);
    position = start + match[0].length;
    const [, lead, word, trail] = /** @type {RegExpMatchArray} */ (match[0].match(RAW_WORD));
    const token = trimApostrophes(normalize(word));
    if (!token) {
      gap += match[0];
      continue;
    }
    gap += lead;
    if (gap) pieces.push({ text: gap, token: null });
    pieces.push({ text: word, token });
    gap = trail;
  }
  gap += text.slice(position);
  if (gap) pieces.push({ text: gap, token: null });
  return pieces;
}

/**
 * A spelling split into pieces, the stressed vowels marked. The reading, letter
 * for letter the same word, has them in uppercase: `ukraIna` marks the i of `Ukraina`.
 * @param {string} reading
 * @param {string} spelling
 * @returns {Part[]}
 */
export function readingParts(reading, spelling) {
  /** @type {Part[]} */
  const parts = [];
  [...spelling].forEach((ch, k) => {
    const marked = reading[k] !== reading[k].toLowerCase();
    const last = parts[parts.length - 1];
    if (last && last.marked === marked) last.text += ch;
    else parts.push({ text: ch, marked });
  });
  return parts;
}
