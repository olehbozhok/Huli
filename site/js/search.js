// @ts-check
// Pure search over the page data: the index, the search layers, the glosser and
// the lookups a word card needs. No DOM, no network.

import {
  clauses,
  fromLookalikes,
  isCyrillic,
  isDigits,
  normalize,
  osaDistance,
  tokenize,
} from "./text.js";
import {
  isInfinitive,
  isVerbForm,
  lemmas,
  numberVariants,
  stemRelation,
  ukKey,
  ukStem,
  withoutPrefix,
  wordFuzzyLimit,
} from "./uk.js";

/** @typedef {import('./types.js').Data} Data */
/** @typedef {import('./types.js').Word} Word */
/** @typedef {import('./types.js').Index} Index */
/** @typedef {import('./types.js').MeaningEntry} MeaningEntry */
/** @typedef {import('./types.js').WordHit} WordHit */
/** @typedef {import('./types.js').SimilarHit} SimilarHit */
/** @typedef {import('./types.js').FamilyNode} FamilyNode */
/** @typedef {import('./types.js').Family} Family */
/** @typedef {import('./types.js').HomeModel} HomeModel */
/** @typedef {import('./types.js').CardNotes} CardNotes */
/** @typedef {import('./types.js').Run} Run */
/** @typedef {import('./types.js').SectionGroup} SectionGroup */
/** @typedef {import('./types.js').MeaningHit} MeaningHit */
/** @typedef {import('./types.js').Decomposition} Decomposition */
/** @typedef {import('./types.js').Compound} Compound */
/** @typedef {import('./types.js').SentenceHit} SentenceHit */
/** @typedef {import('./types.js').Layer} Layer */
/** @typedef {import('./types.js').GlossItem} GlossItem */
/** @typedef {import('./types.js').SearchResult} SearchResult */
/** @typedef {import('./types.js').SectionInfo} SectionInfo */
/** @typedef {import('./types.js').Suffix} Suffix */
/** @typedef {import('./types.js').Ending} Ending */
/** @typedef {import('./types.js').SuffixGroup} SuffixGroup */

/** Version of data.json this code reads. */
export const SCHEMA = 3;

const SUFFIX_MARK = "-";

/** The part of speech (`pos`) of the number words. */
const NUMERAL = "число";

/** How many hits a layer shows at first; the rest are a button away. */
export const LIMITS = Object.freeze({
  similar: 8,
  prefix: 8,
  compound: 3,
  sentences: 5,
  meanings: 20,
});

/** Bounds on the work one query can cause. */
export const BOUNDS = Object.freeze({
  /** Characters of the query that are read. */
  query: 512,
  /** Letters of a token that are read. */
  token: 64,
  /** Tokens of the query that are read. */
  tokens: 32,
  /** Suffixes peeled off one word. */
  suffixes: 4,
});

/**
 * Largest edit distance for the similar layer, by query length: none for 1–2
 * letters (mu would find mi, tu, lu, du, nu), 1 for 3–4, 2 for longer.
 * @param {number} length
 * @returns {number}
 */
export function similarLimit(length) {
  if (length <= 2) return -1;
  return length <= 4 ? 1 : 2;
}

// --- Index ---

/** A note that only points to a section: `(розділ 11)`, `(див. розділи 3, 9a)`. */
const SECTION_REFERENCE = /^\s*(?:див\.\s*)?розділ/u;

/**
 * Build the search index once, after the data is loaded.
 * @param {Data} data
 * @returns {Index}
 */
export function buildIndex(data) {
  /** @type {Map<string, Word>} */
  const words = new Map();
  /** @type {Map<string, number>} */
  const order = new Map();
  /** @type {Map<string, string[]>} */
  const derived = new Map();
  /** @type {Map<string, string>} */
  const numerals = new Map();
  /** @type {MeaningEntry[]} */
  const meanings = [];
  for (const word of data.words) {
    const form = normalize(word.form);
    words.set(form, word);
    order.set(form, order.size);
    for (const part of word.from ?? []) {
      const children = derived.get(part) ?? [];
      if (!children.includes(form)) children.push(form);
      derived.set(part, children);
    }
    word.meanings.forEach((meaning, index) => {
      if (meaning.pos === NUMERAL) numerals.set(form, meaning.section);
      const text = meaning.uk.map((run) => ("t" in run ? run.t : " ")).join("");
      const { main, notes } = splitNotes(text);
      const tokens = tokenize(main).map(meaningKey);
      const noteTokens = tokenize(notes).map(meaningKey);
      meanings.push({
        form,
        meaning: index,
        tokens,
        stems: tokens.map(stemOf),
        lemmas: tokens.map(lemmas),
        notes: noteTokens,
        noteStems: noteTokens.map(stemOf),
        noteLemmas: noteTokens.map(lemmas),
      });
    });
  }
  const forms = [...words.keys()];
  const phrases = forms
    .map((form) => form.split(" "))
    .filter((parts) => parts.length > 1)
    .sort((a, b) => b.length - a.length || b.join(" ").length - a.join(" ").length);
  const suffixes = affixLetters(data.suffixes);
  const endings = affixLetters(data.endings);
  const sentenceTokens = data.sentences.map((s) => tokenize(s.huli));
  /** @type {Map<string, number[]>} */
  const sentencesByToken = new Map();
  const seen = new Set();
  sentenceTokens.forEach((tokens, index) => {
    const key = normalize(data.sentences[index].huli);
    if (seen.has(key)) return; // the same sentence elsewhere: keep the first
    seen.add(key);
    for (const token of new Set(tokens)) {
      const list = sentencesByToken.get(token) ?? [];
      list.push(index);
      sentencesByToken.set(token, list);
    }
  });
  return {
    data,
    words,
    order,
    forms,
    phrases,
    suffixes,
    endings,
    derived,
    numerals,
    depth: derivationDepths(words),
    meanings,
    sentenceTokens,
    sentencesByToken,
  };
}

/**
 * Derivation steps of every form from its roots: through `from`, the parts
 * after the base (`iritai` = `iri + -tai` is 1 deeper than `iri`); a fixed
 * phrase (a form of several words, docs/dictionary.md) is one step above its
 * deepest word (`rakto boma` 1, as `boma` is 0). A root counts 0, and so does a
 * base or a phrase word that is not in the dictionary. `check` forbids cycles;
 * if one slips through, the walk stops where it closes.
 * @param {Map<string, Word>} words
 * @returns {Map<string, number>}
 */
function derivationDepths(words) {
  /** @type {Map<string, number>} */
  const depth = new Map();
  /** @type {Set<string>} */
  const visiting = new Set();
  /**
   * @param {string} form
   * @returns {number}
   */
  const of = (form) => (words.has(form) ? walk(form) : 0);
  /**
   * @param {string} form
   * @returns {number}
   */
  const walk = (form) => {
    const known = depth.get(form);
    if (known !== undefined) return known;
    if (visiting.has(form)) return 0; // a cycle: no deeper base
    visiting.add(form);
    const from = words.get(form)?.from;
    const parts = form.split(" ");
    let found = 0;
    if (from) {
      const [base, ...steps] = from;
      found = steps.length + of(normalize(base));
    } else if (parts.length > 1) {
      found = 1 + Math.max(...parts.map(of));
    }
    visiting.delete(form);
    depth.set(form, found);
    return found;
  };
  for (const form of words.keys()) walk(form);
  return depth;
}

/**
 * Letters of suffixes or endings without the dash, longest first.
 * @param {{form: string}[]} affixes
 * @returns {string[]}
 */
function affixLetters(affixes) {
  return longestFirst(
    affixes
      .map((s) => normalize(s.form).slice(SUFFIX_MARK.length))
      .filter((letters) => letters.length > 0),
  );
}

/**
 * Letter strings, longest first, then alphabetically.
 * @param {string[]} list
 * @returns {string[]}
 */
function longestFirst(list) {
  return [...list].sort((a, b) => b.length - a.length || (a < b ? -1 : 1));
}

/**
 * A meaning's text outside parentheses and the text of its notes in
 * parentheses; notes that only point to a section are dropped.
 * @param {string} text
 * @returns {{main: string, notes: string}}
 */
export function splitNotes(text) {
  let main = "";
  let notes = "";
  let note = "";
  let depth = 0;
  for (const ch of text) {
    if (ch === "(") {
      if (depth > 0) note += " ";
      depth += 1;
      main += " ";
    } else if (ch === ")" && depth > 0) {
      depth -= 1;
      if (depth === 0) {
        if (!SECTION_REFERENCE.test(note)) notes += ` ${note}`;
        note = "";
      } else {
        note += " ";
      }
    } else if (depth > 0) {
      note += ch;
    } else {
      main += ch;
    }
  }
  if (depth > 0 && !SECTION_REFERENCE.test(note)) notes += ` ${note}`; // not closed
  return { main, notes };
}

/**
 * Stem of a meaning token; only Cyrillic words have endings to cut.
 * @param {string} token
 * @returns {string}
 */
function stemOf(token) {
  return isCyrillic(token) ? ukStem(token) : token;
}

/**
 * A token of a meaning or a query as the search by meaning compares it:
 * Ukrainian words without apostrophes (ukKey), other tokens as they are.
 * @param {string} token
 * @returns {string}
 */
function meaningKey(token) {
  return isCyrillic(token) ? ukKey(token) : token;
}

// --- Lookups for the card ---

/**
 * A form as the dictionary writes it (`hou aro` -> `Hou Aro`), or as it is when
 * it is not in the dictionary.
 * @param {Index} index
 * @param {string} form Normalized form.
 * @returns {string}
 */
export function spellingOf(index, form) {
  return index.words.get(form)?.spelling ?? form;
}

/**
 * The notes of a word's card. The note of a row with `nosuf` explains those
 * suffixes; without a note, the suffixes themselves are listed. A note that
 * several meanings share is given once, at the first of them.
 * @param {Word} word
 * @returns {CardNotes}
 */
export function cardNotes(word) {
  /** @type {Set<string>} */
  const seen = new Set();
  /** @param {Run[]} note */
  const first = (note) => {
    const known = seen.size;
    return seen.add(JSON.stringify(note)).size > known;
  };
  return {
    meanings: word.meanings.map((m) =>
      m.note && !m.nosuf.length && first(m.note) ? m.note : null,
    ),
    suffixes: word.meanings
      .filter((m) => m.nosuf.length)
      .flatMap((m) => (m.note ? suffixReasons(m.note) : m.nosuf.map((s) => [{ w: s }])))
      .filter(first),
  };
}

const REASON_BREAK = /;\s*$/;

/**
 * A note about suffixes by reason: a `;` right before a suffix starts the next
 * one (`**-tai** не додають: …; **-kano** не додають: …`).
 * @param {Run[]} note
 * @returns {Run[][]}
 */
function suffixReasons(note) {
  /** @type {Run[][]} */
  const reasons = [[]];
  note.forEach((run, k) => {
    const next = note[k + 1];
    const ends = "t" in run && REASON_BREAK.test(run.t) && next && "w" in next && isSuffix(next.w);
    const kept = ends ? { t: run.t.replace(REASON_BREAK, "") } : run;
    if (!("t" in kept) || kept.t) reasons[reasons.length - 1].push(kept);
    if (ends) reasons.push([]);
  });
  return reasons;
}

/**
 * A form with its short meanings, or null if it is not in the dictionary.
 * @param {Index} index
 * @param {string} form
 * @returns {WordHit | null}
 */
export function wordHit(index, form) {
  const word = index.words.get(form);
  if (!word) return null;
  return { form, shorts: unique(word.meanings.map((m) => m.short)) };
}

/**
 * Forms whose `from` uses the given form or suffix (`-tai`), in dictionary order.
 * @param {Index} index
 * @param {string} part
 * @returns {string[]}
 */
export function derivedFrom(index, part) {
  return [...(index.derived.get(normalize(part)) ?? [])];
}

/** How many generations a family tree shows below its root. */
export const FAMILY_DEPTH = 6;

/** Shortest start that look-alikes in a family share. */
const FAMILY_PREFIX = 3;

/** A shared start this long is enough on its own; a shorter one needs the rest to be a word. */
const FAMILY_LONG_PREFIX = 4;

/**
 * Whether a longer form looks derived from a shorter one it starts with:
 * a long enough start, or a three-letter start whose rest is a word
 * (`pre` + `dau` -> `predau`).
 * @param {Index} index
 * @param {string} start
 * @param {string} longer
 * @returns {boolean}
 */
function lookAlike(index, start, longer) {
  if (start.length >= FAMILY_LONG_PREFIX) return true;
  return start.length === FAMILY_PREFIX && index.words.has(longer.slice(start.length));
}

/**
 * The ancestors of a form through `from` that have no known parent themselves
 * (suffixes are not words), in dictionary order; the form itself when it has
 * none. Safe against cycles.
 * @param {Index} index
 * @param {string} form Normalized form.
 * @returns {string[]} [] for an unknown form.
 */
function rootsOf(index, form) {
  if (!index.words.has(form)) return [];
  /** @type {Set<string>} */
  const roots = new Set();
  /** @type {Set<string>} */
  const seen = new Set();
  /** @param {string} f */
  const climb = (f) => {
    if (seen.has(f)) return;
    seen.add(f);
    const up = (index.words.get(f)?.from ?? []).filter((p) => !isSuffix(p) && index.words.has(p));
    if (up.length === 0) roots.add(f);
    else up.forEach(climb);
  };
  climb(form);
  if (!roots.size) roots.add(form); // a cycle with no way out
  return [...roots].sort(byOrder(index));
}

/**
 * The family of a form: its ancestors through `from` (suffixes are not words),
 * every descendant of each, and look-alike forms with no formula in `from`.
 * Safe against cycles; trees stop FAMILY_DEPTH generations below the root.
 * @param {Index} index
 * @param {string} form Normalized form.
 * @returns {Family}
 */
export function family(index, form) {
  const rootList = rootsOf(index, form);
  const inTree = new Set();
  /**
   * @param {string} f
   * @param {Set<string>} path Forms above it, against cycles.
   * @returns {FamilyNode}
   */
  const grow = (f, path) => {
    inTree.add(f);
    const word = /** @type {Word} */ (index.words.get(f));
    const below = path.size >= FAMILY_DEPTH ? [] : (index.derived.get(f) ?? []);
    const next = new Set(path).add(f);
    return {
      form: f,
      shorts: unique(word.meanings.map((m) => m.short)),
      from: word.from,
      current: f === form,
      children: below.filter((c) => !next.has(c) && index.words.has(c)).map((c) => grow(c, next)),
    };
  };
  const tree = rootList.map((r) => grow(r, new Set()));

  /** @param {string} f */
  const free = (f) =>
    index.words.has(f) &&
    !inTree.has(f) &&
    !isSuffix(f) &&
    !f.includes(" ") &&
    !index.words.get(f)?.from;
  const found = new Set();
  // forward: forms that start with a root or with the form
  for (const start of [...rootList, form]) {
    for (const f of index.forms) {
      if (f !== start && f.startsWith(start) && free(f) && lookAlike(index, start, f)) {
        found.add(f);
      }
    }
  }
  // backward: shorter forms the form starts with, unless it has a formula in `from`
  // or it is a phrase
  if (index.words.has(form) && !index.words.get(form)?.from && !form.includes(" ")) {
    for (let cut = FAMILY_PREFIX; cut < form.length; cut++) {
      const start = form.slice(0, cut);
      if (!free(start) || !lookAlike(index, start, form)) continue;
      found.add(start);
      const rest = form.slice(cut);
      // a possible compound: both parts; a shorter rest is too often chance (stulka: ka)
      if (rest.length >= FAMILY_PREFIX && free(rest)) found.add(rest);
    }
  }
  const similar = [...found]
    .sort(byOrder(index))
    .map((f) => /** @type {WordHit} */ (wordHit(index, f)));
  return { roots: rootList, tree, similar };
}

/**
 * Comparator of forms by their place in the dictionary.
 * @param {Index} index
 * @returns {(a: string, b: string) => number}
 */
function byOrder(index) {
  return (a, b) => (index.order.get(a) ?? 0) - (index.order.get(b) ?? 0);
}

/**
 * Forms made with a suffix, with or without its dash.
 * @param {Index} index
 * @param {string} suffix
 * @returns {string[]}
 */
export function suffixWords(index, suffix) {
  const letters = normalize(suffix).replace(/^-/, "");
  return derivedFrom(index, SUFFIX_MARK + letters);
}

/**
 * Fixed phrases that contain a form as a word, or a phrase as a run of
 * words (`doke` -> `lu doke`, `ta doke`), in dictionary order.
 * @param {Index} index
 * @param {string} form
 * @returns {string[]}
 */
export function phrasesWith(index, form) {
  const wanted = tokenize(form);
  if (wanted.length === 0) return [];
  return index.forms.filter((other) => {
    if (other === form || !other.includes(" ")) return false;
    return containsRun(other.split(" "), wanted);
  });
}

/**
 * Sentences whose Huli text has the words of `text` next to each other, in order.
 * @param {Index} index
 * @param {string} text A form or several words.
 * @returns {SentenceHit[]}
 */
export function sentencesWith(index, text) {
  const wanted = tokenize(text);
  if (wanted.length === 0) return [];
  const candidates = index.sentencesByToken.get(wanted[0]) ?? [];
  return candidates
    .filter((i) => containsRun(index.sentenceTokens[i], wanted))
    .map((i) => sentenceHit(index, i));
}

/**
 * Sentences whose Huli text has all the given tokens, anywhere; those with
 * the tokens next to each other, in order, come first.
 * @param {Index} index
 * @param {string[]} tokens
 * @returns {SentenceHit[]}
 */
export function sentencesWithAll(index, tokens) {
  if (tokens.length === 0) return [];
  const lists = tokens.map((t) => index.sentencesByToken.get(t) ?? []);
  const [shortest, ...others] = [...lists].sort((a, b) => a.length - b.length);
  const sets = others.map((list) => new Set(list));
  const all = shortest.filter((i) => sets.every((s) => s.has(i)));
  const together = all.filter((i) => containsRun(index.sentenceTokens[i], tokens));
  const first = new Set(together);
  return [...together, ...all.filter((i) => !first.has(i))].map((i) => sentenceHit(index, i));
}

/**
 * @param {string[]} tokens
 * @param {string[]} run
 * @returns {boolean}
 */
function containsRun(tokens, run) {
  for (let start = 0; start + run.length <= tokens.length; start++) {
    if (run.every((token, k) => tokens[start + k] === token)) return true;
  }
  return false;
}

/**
 * @param {Index} index
 * @param {number} i
 * @returns {SentenceHit}
 */
function sentenceHit(index, i) {
  return { index: i, sentence: index.data.sentences[i] };
}

// --- Decomposition, compounds and similar forms ---

/**
 * Ways to read the end of a word as known suffixes: each is the rest of the
 * word and the suffix letters peeled off, outermost last. An ending (`-a`)
 * can only be outermost: it ends the word. At most BOUNDS.suffixes parts;
 * the rest keeps at least one letter.
 * @param {Index} index
 * @param {string} word
 * @returns {{rest: string, suffixes: string[]}[]}
 */
function peelings(index, word) {
  /** @type {{rest: string, suffixes: string[]}[]} */
  const found = [];
  /** @type {{rest: string, suffixes: string[]}[]} */
  let level = [{ rest: word, suffixes: [] }];
  const outermost = longestFirst([...index.endings, ...index.suffixes]);
  for (let depth = 0; depth < BOUNDS.suffixes && level.length > 0; depth++) {
    /** @type {{rest: string, suffixes: string[]}[]} */
    const next = [];
    for (const { rest, suffixes } of level) {
      for (const letters of depth === 0 ? outermost : index.suffixes) {
        if (!rest.endsWith(letters) || rest.length <= letters.length) continue;
        next.push({ rest: rest.slice(0, -letters.length), suffixes: [letters, ...suffixes] });
      }
    }
    found.push(...next);
    level = next;
  }
  return found;
}

/**
 * Read a word as a known base plus known suffixes, peeled from the end,
 * longest suffix first. The chain to the deepest base wins (most suffixes);
 * among equals, the first found. Null if no remainder is a known form.
 * @param {Index} index
 * @param {string} word A normalized single word.
 * @returns {Decomposition | null}
 */
export function decompose(index, word) {
  /** @type {{rest: string, suffixes: string[]} | null} */
  let best = null;
  for (const peeled of peelings(index, word)) {
    if (!isSingleForm(index, peeled.rest)) continue;
    if (!best || peeled.suffixes.length > best.suffixes.length) best = peeled;
  }
  return best ? decomposition(index, best.rest, best.suffixes, index.words.has(word)) : null;
}

/**
 * @param {Index} index
 * @param {string} base A known form.
 * @param {string[]} suffixes Suffix letters in the order they are added.
 * @param {boolean} alsoReads
 * @returns {Decomposition}
 */
function decomposition(index, base, suffixes, alsoReads) {
  let form = base;
  const steps = suffixes.map((letters) => {
    form += letters;
    const hit = wordHit(index, form);
    return { form, known: hit !== null, shorts: hit ? hit.shorts : [] };
  });
  return {
    base: /** @type {WordHit} */ (wordHit(index, base)),
    suffixes: suffixes.map((letters) => SUFFIX_MARK + letters),
    steps,
    alsoReads,
  };
}

/**
 * A decomposition after correcting the word a little, when it has none as
 * written: known suffixes peeled and the rest read as its nearest similar
 * form (`dubatapin` -> dubatai + -pin), or the last suffix one letter off
 * (`dubataipinn` -> dubatai + -pin; only suffixes of three letters or more).
 * The fewest corrections win, then the longest base (more of the word is a
 * known form), then the fewest suffixes. Null if none.
 * @param {Index} index
 * @param {string} word A normalized single word.
 * @returns {Decomposition | null}
 */
export function nearDecompose(index, word) {
  /** @type {{base: string, suffixes: string[], cost: number} | null} */
  let best = null;
  /** @param {string} base @param {string[]} suffixes @param {number} cost */
  const offer = (base, suffixes, cost) => {
    const key = [cost, -base.length, suffixes.length];
    if (!best || compareKeys(key, [best.cost, -best.base.length, best.suffixes.length]) < 0) {
      best = { base, suffixes, cost };
    }
  };
  for (const { rest, suffixes } of peelings(index, word)) {
    const [nearest] = similarForms(index, rest).filter((h) => !h.form.includes(" "));
    if (nearest) offer(nearest.form, suffixes, nearest.distance);
  }
  for (const letters of index.suffixes) {
    if (letters.length < 3) continue;
    for (let size = letters.length - 1; size <= letters.length + 1; size++) {
      if (size >= word.length) continue;
      const tail = word.slice(word.length - size);
      if (tail === letters || osaDistance(tail, letters, 1) > 1) continue;
      const rest = word.slice(0, word.length - size);
      if (isSingleForm(index, rest)) offer(rest, [letters], 1);
      const inner = decompose(index, rest);
      if (inner && !endingOf(index, inner.suffixes.at(-1) ?? "")) {
        const innerLetters = inner.suffixes.map((s) => s.slice(SUFFIX_MARK.length));
        offer(inner.base.form, [...innerLetters, letters], 1);
      }
    }
  }
  const found = /** @type {{base: string, suffixes: string[], cost: number} | null} */ (best);
  return found ? decomposition(index, found.base, found.suffixes, false) : null;
}

/**
 * Readings of a word as two or three known single-word forms written
 * together, each of at least two letters (`dudek` = du + dek). Fewer parts
 * first, then a longer shortest part, then a longer first part.
 * @param {Index} index
 * @param {string} word A normalized single word.
 * @returns {Compound[]}
 */
export function compounds(index, word) {
  const MIN_PART = 2;
  /** @type {string[][]} */
  const found = [];
  for (let i = MIN_PART; i <= word.length - MIN_PART; i++) {
    const first = word.slice(0, i);
    if (!isSingleForm(index, first)) continue;
    const rest = word.slice(i);
    if (isSingleForm(index, rest)) found.push([first, rest]);
    for (let j = MIN_PART; j <= rest.length - MIN_PART; j++) {
      const [second, third] = [rest.slice(0, j), rest.slice(j)];
      if (isSingleForm(index, second) && isSingleForm(index, third)) {
        found.push([first, second, third]);
      }
    }
  }
  const shortest = (/** @type {string[]} */ parts) => Math.min(...parts.map((p) => p.length));
  return found
    .sort((a, b) => a.length - b.length || shortest(b) - shortest(a) || b[0].length - a[0].length)
    .map((parts) => ({ parts: parts.map((p) => /** @type {WordHit} */ (wordHit(index, p))) }));
}

/**
 * @param {Index} index
 * @param {string} form
 * @returns {boolean}
 */
function isSingleForm(index, form) {
  return index.words.has(form) && !form.includes(" ");
}

/**
 * Forms at an edit distance of at most similarLimit(query length), the query
 * itself excluded; nearest first, then by form.
 * @param {Index} index
 * @param {string} query A normalized word.
 * @returns {SimilarHit[]}
 */
export function similarForms(index, query) {
  const limit = similarLimit(query.length);
  if (limit < 0) return [];
  /** @type {SimilarHit[]} */
  const found = [];
  for (const form of index.forms) {
    if (form === query) continue;
    const distance = osaDistance(query, form, limit);
    if (distance <= limit) {
      found.push({ .../** @type {WordHit} */ (wordHit(index, form)), distance });
    }
  }
  return found.sort((a, b) => a.distance - b.distance || compare(a.form, b.form));
}

// --- Search ---

/**
 * Search the dictionary (see searchLayers) and find out whether the query is a
 * compound number.
 * @param {Index} index
 * @param {string} query
 * @returns {SearchResult}
 */
export function search(index, query) {
  const result = searchLayers(index, query);
  return { ...result, numbers: numbersSection(index, result) };
}

/**
 * The section on numbers when a result reads the query, or a word of it, as a
 * number made of number words: `dudek`, `mil nautsent`, or digits that are no
 * number word themselves (`20`). Null for anything else.
 * @param {Index} index
 * @param {SearchResult} result
 * @returns {string | null}
 */
function numbersSection(index, { mode, terms, layers, gloss }) {
  /** @param {WordHit[]} parts */
  const isCompound = (parts) => parts.length > 0 && parts.every((p) => index.numerals.has(p.form));
  /** @param {GlossItem} item A number word, also with the ending of the ordinal (`kvina`). */
  const isNumeral = ({ match, form, suffixes }) =>
    (match === "exact" || match === "decomposition") &&
    index.numerals.has(form ?? "") &&
    suffixes.every((s) => endingOf(index, s) !== null);
  const found =
    mode === "meaning"
      ? terms.every(isDigits) && !layers.some((l) => l.id === "uk-meaning")
      : layers.some((l) => l.id === "compound" && isCompound(l.hits[0].parts)) ||
        gloss.some((item) => isCompound(item.parts)) ||
        (gloss.length > 1 && gloss.every(isNumeral));
  return found ? (index.numerals.values().next().value ?? null) : null;
}

/**
 * Search the dictionary by layers. The mode depends on the query: a known suffix
 * (`-pin`) is shown as such; Cyrillic or only digits search the meanings;
 * one Latin word goes through the word layers; several Latin words are
 * glossed. Tokens that mix Latin letters with Cyrillic look-alikes are read
 * as Latin.
 * @param {Index} index
 * @param {string} query
 * @returns {SearchResult}
 */
function searchLayers(index, query) {
  const normalized = normalize(query.slice(0, BOUNDS.query));
  const parts = queryClauses(normalized);
  const terms = parts.flat();
  /** @type {SearchResult} */
  const result = { query: normalized, terms, mode: "empty", layers: [], gloss: [], numbers: null };
  if (terms.length === 0) return result;
  if (isSuffix(normalized) && terms.length === 1) {
    const suffix = suffixOf(index, SUFFIX_MARK + terms[0]);
    if (suffix) return { ...result, mode: "word", layers: [suffixLayer(index, suffix)] };
  }
  if (terms.some(isCyrillic) || terms.every(isDigits)) {
    return { ...result, mode: "meaning", layers: searchMeanings(index, terms) };
  }
  if (terms.length === 1) {
    return { ...result, mode: "word", layers: searchWord(index, terms[0]) };
  }
  return {
    ...result,
    mode: "gloss",
    gloss: gloss(index, parts),
    layers: nonEmpty([layer("sentences", sentencesWithAll(index, terms), LIMITS.sentences)]),
  };
}

/**
 * The query's tokens by clause, within BOUNDS, look-alikes converted.
 * @param {string} normalized
 * @returns {string[][]}
 */
function queryClauses(normalized) {
  let left = BOUNDS.tokens;
  /** @type {string[][]} */
  const result = [];
  for (const clause of clauses(normalized)) {
    if (left <= 0) break;
    const tokens = clause.slice(0, left).map((t) => fromLookalikes(t.slice(0, BOUNDS.token)));
    left -= tokens.length;
    result.push(tokens);
  }
  return result;
}

/**
 * @param {Index} index
 * @param {Suffix} suffix
 * @returns {Layer}
 */
function suffixLayer(index, suffix) {
  const nav = suffix.section ? sectionNav(index, suffix.section) : null;
  const hit = { form: suffix.form, shorts: nav ? [nav.section.title] : [] };
  return layer("suffix", [hit], 1);
}

/**
 * Layers for one Latin word.
 * @param {Index} index
 * @param {string} word
 * @returns {Layer[]}
 */
function searchWord(index, word) {
  const exact = wordHit(index, word);
  const decomposition = decompose(index, word);
  const guessing = !exact && !decomposition;
  const compound = guessing ? compounds(index, word) : [];
  const near = guessing ? nearDecompose(index, word) : null;
  const similar = similarForms(index, word);
  const shown = new Set([word, ...similar.slice(0, LIMITS.similar).map((h) => h.form)]);
  const prefix = index.forms
    .filter((form) => form.startsWith(word) && !shown.has(form))
    .sort((a, b) => a.length - b.length || compare(a, b))
    .map((form) => /** @type {WordHit} */ (wordHit(index, form)));
  return nonEmpty([
    layer("exact", exact ? [exact] : [], 1),
    layer("decomposition", decomposition ? [decomposition] : [], 1),
    layer("compound", compound, LIMITS.compound),
    layer("near", near ? [near] : [], 1),
    layer("similar", similar, LIMITS.similar),
    layer("prefix", prefix, LIMITS.prefix),
    layer("sentences", sentencesWith(index, word), LIMITS.sentences),
  ]);
}

/**
 * Glosser rows, clause by clause: the longest fixed phrases first, then word
 * by word. A phrase never spans two clauses.
 * @param {Index} index
 * @param {string[][]} parts Tokens of each clause.
 * @returns {GlossItem[]}
 */
export function gloss(index, parts) {
  /** @type {GlossItem[]} */
  const rows = [];
  for (const terms of parts) {
    let at = 0;
    while (at < terms.length) {
      const phrase = index.phrases.find((words) => words.every((p, k) => terms[at + k] === p));
      if (phrase) {
        const form = phrase.join(" ");
        rows.push({
          ...row(form, "phrase", form, wordHit(index, form)?.shorts ?? []),
          alternative: phrase.map((word) => glossWord(index, word)),
        });
        at += phrase.length;
        continue;
      }
      rows.push(glossWord(index, terms[at]));
      at += 1;
    }
  }
  return rows;
}

/**
 * One word: exact; a decomposition, shown from its deepest known step; a
 * compound; a corrected decomposition; the nearest similar form; or nothing.
 * @param {Index} index
 * @param {string} term
 * @returns {GlossItem}
 */
function glossWord(index, term) {
  const exact = wordHit(index, term);
  if (exact) return row(term, "exact", term, exact.shorts);
  const found = decompose(index, term);
  if (found) return fromDecomposition(term, "decomposition", found);
  const [compound] = compounds(index, term);
  if (compound) return { ...row(term, "compound", null, []), parts: compound.parts };
  const near = nearDecompose(index, term);
  if (near) return fromDecomposition(term, "near", near);
  const [nearest] = similarForms(index, term);
  if (nearest) return row(term, "similar", nearest.form, nearest.shorts);
  return row(term, "none", null, []);
}

/**
 * A row for a decomposition, from its deepest known step: `dubatai + -pin`.
 * @param {string} term
 * @param {"decomposition" | "near"} match
 * @param {Decomposition} d
 * @returns {GlossItem}
 */
function fromDecomposition(term, match, d) {
  const whole = d.steps.length - 1;
  let at = -1;
  for (let k = 0; k < whole; k++) if (d.steps[k].known) at = k;
  if (at < 0) return { ...row(term, match, d.base.form, d.base.shorts), suffixes: d.suffixes };
  const step = d.steps[at];
  return { ...row(term, match, step.form, step.shorts), suffixes: d.suffixes.slice(at + 1) };
}

/**
 * @param {string} text
 * @param {GlossItem["match"]} match
 * @param {string | null} form
 * @param {string[]} shorts
 * @returns {GlossItem}
 */
function row(text, match, form, shorts) {
  return { text, form, match, shorts, suffixes: [], parts: [], alternative: [] };
}

// --- Search by meaning ---

/**
 * Shortest query word matched as the start of a meaning word; digits never
 * are (`1` ~ `11f`).
 */
const MIN_PREFIX = 3;

/**
 * Shortest query word that alone lets a meaning with only some of the words in,
 * while any meaning has them all: «з» or «у» alone do not.
 */
const MIN_PARTIAL = 3;

/** Rank of a match between a query word and a meaning word; lower is better. */
const RANK = Object.freeze({ word: 0, stem: 1, prefix: 2, fuzzy: 3 });
const RANK_LAYERS = /** @type {const} */ (["uk-word", "uk-stem", "uk-prefix", "uk-fuzzy"]);

/**
 * A query word and what it may match: the word itself (`self`), its
 * dictionary forms (`lemma`, uk.js) and the same number written the other
 * way (`number`).
 * - self: the word, its stem, a related stem, a word it starts, a stem one letter
 *   off. A word with a dictionary form is no typo or start of another word, and
 *   its own stem is only a related one (`піду` is `йти` before `під`);
 * - number: only the same token, ranked as the word;
 * - lemma: the same token, ranked as the word; an equal or related stem, a
 *   little below a related stem.
 * A meaning word that is another form of the variant ranks as a related stem.
 * @typedef {object} Variant
 * @property {"self" | "number" | "lemma"} kind
 * @property {string} token
 * @property {string} stem
 * @property {boolean} cyrillic
 * @property {boolean} verb Whether the token can only be a verb.
 * @property {boolean} irregular Whether the query word has dictionary forms.
 * @property {boolean} prefix Whether a meaning word may merely start with it.
 * @property {number} fuzzy Largest edit distance to a whole meaning word
 *   (self, Cyrillic only; 0 for none).
 * @property {Map<string, number>} distances Per meaning word, cached for one query.
 */

/**
 * What a query word may match: its variants, and as a last resort the verbs it
 * may be with a prefix cut off (`побачити` is also `бачити`).
 * @typedef {object} QueryWord
 * @property {Variant[]} variants
 * @property {{token: string, stem: string}[]} bare Dictionary forms included.
 * @property {boolean} verb Whether the word can only be a verb.
 */

/**
 * @param {string} term
 * @returns {QueryWord}
 */
function queryWord(term) {
  const numbers = numberVariants(term);
  const known = lemmas(term);
  const rests = isCyrillic(term) ? withoutPrefix(term) : [];
  const verb = isVerbForm(term) || rests.flatMap(lemmas).some(isInfinitive); // `вип'ю`: пити
  /** @type {(kind: Variant["kind"], token: string) => Variant} */
  const variant = (kind, token) => {
    // a number word is a number: no stems (`десять` is not `десь`)
    const cyrillic = isCyrillic(token) && !(kind === "self" && numbers.length > 0);
    return {
      kind,
      token,
      stem: stemOf(token),
      cyrillic,
      verb: kind === "self" ? verb : isVerbForm(token),
      irregular: known.length > 0,
      prefix:
        kind === "self" && token.length >= MIN_PREFIX && !isDigits(token) && known.length === 0,
      // `мене` is not `менш`
      fuzzy: kind === "self" && cyrillic && known.length === 0 ? wordFuzzyLimit(token.length) : 0,
      distances: new Map(),
    };
  };
  return {
    variants: [
      variant("self", term),
      ...numbers.map((t) => variant("number", t)),
      ...known.map((t) => variant("lemma", t)),
    ],
    bare: rests.flatMap((t) => [t, ...lemmas(t)]).map((token) => ({ token, stem: ukStem(token) })),
    verb,
  };
}

/** How much lower a dictionary form ranks when the meaning has only its stem. */
const LEMMA_STEM_PENALTY = 0.5;

/**
 * Quality of the best match of a variant against one meaning word (a RANK,
 * plus a fraction for a weaker lemma match), or null.
 * @param {Variant} v
 * @param {string} token
 * @param {string} stem
 * @param {readonly string[]} forms Dictionary forms of the meaning word.
 * @returns {number | null}
 */
function relate(v, token, stem, forms) {
  if (token === v.token) return RANK.word;
  if (v.kind === "number") return null;
  if (forms.includes(v.token)) return RANK.stem;
  if (v.kind === "lemma") {
    const relation = relationTo(v, token, stem);
    return relation && relation !== "near" ? RANK.stem + LEMMA_STEM_PENALTY : null;
  }
  const relation = relationTo(v, token, stem);
  if (relation === "equal") return v.irregular ? RANK.stem : RANK.word;
  if (relation === "alternate" || relation === "prefix") return RANK.stem;
  if (v.prefix && token.startsWith(v.token)) return RANK.prefix;
  const distance = wordDistance(v, token);
  if (distance <= v.fuzzy) return RANK.fuzzy + (distance - 1) * FUZZY_STEP;
  if (relation === "near") return RANK.fuzzy;
  return null;
}

/**
 * How a variant relates to a meaning word by their stems (stemRelation). A verb
 * and another word one letter off are two words (`працювати`, `правий`).
 * @param {Variant} v
 * @param {string} token
 * @param {string} stem
 * @returns {ReturnType<typeof stemRelation>}
 */
function relationTo(v, token, stem) {
  const relation = v.cyrillic ? stemRelation(v.stem, stem) : null;
  return relation === "near" && v.verb && !isVerbForm(token) ? null : relation;
}

/** How much lower each further edit ranks a whole-word fuzzy match. */
const FUZZY_STEP = 0.25;

/**
 * Edit distance between a query word and a whole meaning word, or more than
 * the variant allows; cached per meaning word for the query.
 * @param {Variant} v
 * @param {string} token
 * @returns {number}
 */
function wordDistance(v, token) {
  if (v.fuzzy === 0 || Math.abs(token.length - v.token.length) > v.fuzzy) return Infinity;
  let distance = v.distances.get(token);
  if (distance === undefined) {
    distance = osaDistance(v.token, token, v.fuzzy);
    v.distances.set(token, distance);
  }
  return distance;
}

/**
 * Best match quality of a query word's variants among some meaning words, or null.
 * @param {Variant[]} variants
 * @param {string[]} tokens
 * @param {string[]} stems
 * @param {(readonly string[])[]} forms Dictionary forms of each token (uk.js).
 * @returns {number | null}
 */
function bestRank(variants, tokens, stems, forms) {
  /** @type {number | null} */
  let best = null;
  for (const v of variants) {
    for (let k = 0; k < tokens.length; k++) {
      const found = relate(v, tokens[k], stems[k], forms[k]);
      if (found !== null && (best === null || found < best)) best = found;
      if (best === RANK.word) return best;
    }
  }
  return best;
}

/**
 * Whether a meaning has a query word without its prefix, as an infinitive: only
 * verbs take these prefixes (`погода` is not `по` + `година`).
 * @param {QueryWord["bare"]} bare
 * @param {MeaningEntry} entry
 * @returns {boolean}
 */
function hasBare(bare, entry) {
  return bare.some(({ token, stem }) =>
    entry.tokens.some(
      (t, k) => isInfinitive(t) && (t === token || stemRelation(stem, entry.stems[k]) === "equal"),
    ),
  );
}

/**
 * How a query word was found in a meaning: outside notes, only in a note, only
 * without its prefix, or as the root the word leads to (lead).
 * @typedef {{rank: number, place: "main" | "note" | "bare" | "root"}} Match
 */

/**
 * How a query word is found in a meaning as it is, or null.
 * @param {MeaningEntry} entry
 * @param {Variant[]} variants
 * @returns {Match | null}
 */
function matchWord(entry, variants) {
  const main = bestRank(variants, entry.tokens, entry.stems, entry.lemmas);
  if (main !== null) return { rank: main, place: "main" };
  const note = bestRank(variants, entry.notes, entry.noteStems, entry.noteLemmas);
  return note === null ? null : { rank: note, place: "note" };
}

/**
 * How every meaning matches each of the query words; null for a word it does
 * not have. A word that is neither a whole meaning nor in a base's meaning is
 * also looked up without its prefix and led to its root (lead): `вибачати`
 * (**par**) is not `бачити`, while `побачити` is.
 * @param {Index} index
 * @param {QueryWord[]} queries
 * @returns {(Match | null)[][]}
 */
function matchMeanings(index, queries) {
  /** @type {(Match | null)[][]} */
  const found = index.meanings.map((entry) => queries.map((q) => matchWord(entry, q.variants)));
  queries.forEach((query, k) => {
    const own = index.meanings.filter((entry, i) => {
      const match = found[i][k];
      return match?.place === "main" && match.rank === RANK.word && !isSuffix(entry.form);
    });
    const { token } = query.variants[0];
    const settled = own.some(
      ({ form, tokens }) =>
        index.depth.get(form) === 0 || (tokens.length === 1 && tokens[0] === token),
    );
    if (settled) return;
    const { bare, roots } = lead(
      index,
      query,
      own,
      found.some((ranks) => ranks[k]?.rank === RANK.word),
    );
    index.meanings.forEach((entry, i) => {
      if (queries.length === 1 && roots.has(entry))
        found[i][k] = { rank: RANK.word, place: "root" };
      else if (bare.has(entry)) found[i][k] ??= { rank: RANK.fuzzy, place: "bare" };
    });
  });
  return found;
}

/**
 * Where a word leads that no root has in its meaning: `bare`, the meanings with
 * the verb without its prefix, and `roots`, the meanings of roots to show right
 * after the exact ones:
 * - the verb without its prefix, in the root of a derived word that has the verb
 *   (`побачити`: **viditai** comes from **vidi**, `бачити`);
 * - the verb without its prefix as a whole meaning of a root, when no meaning
 *   has the verb itself (`поїсти`: **komo**);
 * - else the only root of the words made right from it that have the verb
 *   (`сісти`: **stultai** comes from **stul**), if it is a verb too. Then the
 *   verb without its prefix is another word and `bare` is empty (`пробачити` in
 *   **partai** is **par**, not `бачити`).
 * @param {Index} index
 * @param {QueryWord} query
 * @param {MeaningEntry[]} own Meanings that have the word itself.
 * @param {boolean} known Whether some meaning or note has the word itself.
 * @returns {{bare: Set<MeaningEntry>, roots: Set<MeaningEntry>}}
 */
function lead(index, { variants, bare, verb }, own, known) {
  const derived = own.filter(({ form }) => index.words.get(form)?.from);
  // the word or its dictionary form before a mere stem: `почути` is not `почуватися`
  const same = derived.filter(({ tokens }) => variants.some((v) => tokens.includes(v.token)));
  const evidence = same.length ? same : derived;
  /** @param {MeaningEntry[]} entries */
  const rootsOfAll = (entries) => new Set(entries.flatMap(({ form }) => rootsOf(index, form)));

  const direct = rootsOfAll(
    evidence.filter((entry) => index.depth.get(entry.form) === 1 && hasVerb(entry, variants)),
  );
  const withBare = index.meanings.filter((entry) => hasBare(bare, entry));
  const bases = withBare.filter(({ form }) => index.depth.get(form) === 0);
  const evident = rootsOfAll(evidence);
  const confirmed = bases.filter(({ form }) => evident.has(form));
  if (confirmed.length || !direct.size) {
    const whole = known ? [] : bases.filter(({ tokens }) => tokens.length === 1);
    const lifted = confirmed.length ? confirmed : whole;
    // a noun stays first: `злам` is **krekpin** before **krek**
    return { bare: new Set(withBare), roots: new Set(verb || direct.size ? lifted : []) };
  }
  const roots = index.meanings.filter(
    ({ form, meaning, tokens }) =>
      direct.size === 1 && direct.has(form) && meaning === 0 && tokens.some(isInfinitive),
  );
  return { bare: new Set(), roots: new Set(roots) };
}

/**
 * Whether a meaning has the query word as an infinitive.
 * @param {MeaningEntry} entry
 * @param {Variant[]} variants
 * @returns {boolean}
 */
function hasVerb({ tokens, stems, lemmas: forms }, variants) {
  return tokens.some(
    (t, k) => isInfinitive(t) && bestRank(variants, [t], [stems[k]], [forms[k]]) === RANK.word,
  );
}

/**
 * Whether a meaning's words are the query words (number words and digits
 * alike). A one-word query also is the one-word meaning of the same word: by
 * its stem or its alternation (`року` is `рік`, `бачу` is `бачити`) or by
 * its dictionary form itself (`мене` is `я`), but not by a word it starts,
 * a stem one letter off or a stem of its dictionary form (`друзі` is not `другий`).
 * @param {MeaningEntry} entry
 * @param {string[]} terms
 * @param {QueryWord[]} queries
 * @returns {boolean}
 */
function isWholeMeaning(entry, terms, queries) {
  if (entry.tokens.length !== terms.length) return false;
  if (terms.length === 1) {
    const [token, stem] = [entry.tokens[0], entry.stems[0]];
    return queries[0].variants.some((v) => sameWord(v, token, stem));
  }
  return terms.every(
    (t, k) => entry.tokens[k] === t || numberVariants(t).includes(entry.tokens[k]),
  );
}

/**
 * Whether a meaning word is the query word itself, in another form.
 * @param {Variant} v
 * @param {string} token
 * @param {string} stem
 * @returns {boolean}
 */
function sameWord(v, token, stem) {
  if (token === v.token) return true;
  // a word with a dictionary form is that form and nothing else (`допоміг` is not `допомога`)
  if (v.kind !== "self" || !v.cyrillic || v.irregular) return false;
  if (v.verb && !isInfinitive(token)) return false; // `жартую` is not `жарт`, `випити` not `випите`
  const relation = relationTo(v, token, stem);
  return relation === "equal" || relation === "alternate";
}

const MEANING_LAYERS = /** @type {const} */ ([
  "uk-meaning",
  "uk-root",
  ...RANK_LAYERS,
  "uk-partial",
  "uk-note",
  "uk-bare",
  "uk-suffix",
]);
const ROOT = MEANING_LAYERS.indexOf("uk-root");
const RANKED = MEANING_LAYERS.indexOf(RANK_LAYERS[0]);
const PARTIAL = MEANING_LAYERS.indexOf("uk-partial");
const NOTE = MEANING_LAYERS.indexOf("uk-note");
const BARE = MEANING_LAYERS.indexOf("uk-bare");
const SUFFIX = MEANING_LAYERS.indexOf("uk-suffix");

/**
 * Layers for a search among the meanings (Cyrillic or digits).
 *
 * A meaning that is exactly the query comes first (`uk-meaning`), then the root
 * a verb leads to (`uk-root`, see lead). The other
 * meanings that have every query word outside notes fall into the layer of
 * their weakest match (`uk-word` … `uk-fuzzy`). Meanings with only some of
 * the words follow (`uk-partial`): one of the words they have must be at
 * least MIN_PARTIAL letters long, unless no meaning has all the words.
 * Meanings that need a note for a word follow (`uk-note`), then those that have
 * a word only without its prefix (`uk-bare`). Suffixes come after every word
 * (`uk-suffix`), in the order their meanings would have given them.
 *
 * A form is listed once, in the best layer of its meanings. Within a layer:
 * fewer missing words, fewer words found only in notes, more letters of the
 * query found, better matches, fewer derivation steps from the root (a base
 * before the words and fixed phrases made from it), fewer words in the meaning,
 * then dictionary order.
 * @param {Index} index
 * @param {string[]} terms
 * @returns {Layer[]}
 */
function searchMeanings(index, terms) {
  const keys = terms.map(meaningKey);
  const queries = keys.map(queryWord);
  /** @type {{entry: MeaningEntry, layer: number, key: number[], shortOnly: boolean}[]} */
  const matches = [];
  let anyFull = false;
  const matched = matchMeanings(index, queries);
  for (const [i, entry] of index.meanings.entries()) {
    const ranks = matched[i];
    const found = ranks.filter((r) => r !== null);
    if (found.length === 0) continue;
    const missing = terms.length - found.length;
    /** @type {number} */
    let layer;
    let shortOnly = false;
    if (found.some((r) => r.place === "root")) {
      layer = ROOT;
    } else if (found.some((r) => r.place === "bare")) {
      layer = BARE;
    } else if (missing > 0) {
      layer = PARTIAL;
      shortOnly = !keys.some((t, k) => ranks[k] !== null && t.length >= MIN_PARTIAL);
    } else if (found.some((r) => r.place === "note")) {
      layer = NOTE;
    } else {
      anyFull ||= !isSuffix(entry.form);
      const weakest = Math.floor(Math.max(...found.map((r) => r.rank)));
      layer = isWholeMeaning(entry, keys, queries) ? 0 : RANKED + weakest;
    }
    const notes = found.filter((r) => r.place === "note").length;
    const letters = keys.reduce((sum, t, k) => sum + (ranks[k] ? t.length : 0), 0);
    const score = found.reduce((sum, r) => sum + r.rank, 0);
    const depth = index.depth.get(entry.form) ?? 0;
    const key = [missing, notes, -letters, score, depth, entry.tokens.length];
    matches.push({ entry, layer, key, shortOnly });
  }
  /** Per form: its best layer, the best key there and the meanings in that layer. */
  /** @type {Map<string, {layer: number, key: number[], meanings: number[]}>} */
  const best = new Map();
  for (const { entry, layer, key, shortOnly } of matches) {
    if (shortOnly && anyFull) continue;
    const current = best.get(entry.form);
    if (!current || layer < current.layer) {
      best.set(entry.form, { layer, key, meanings: [entry.meaning] });
    } else if (layer === current.layer) {
      current.meanings.push(entry.meaning);
      if (compareKeys(key, current.key) < 0) current.key = key;
    }
  }
  /** @type {MeaningHit[][]} */
  const groups = MEANING_LAYERS.map(() => []);
  const sorted = [...best.entries()].sort(
    ([a, x], [b, y]) =>
      Number(isSuffix(a)) - Number(isSuffix(b)) ||
      x.layer - y.layer ||
      compareKeys(x.key, y.key) ||
      (index.order.get(a) ?? 0) - (index.order.get(b) ?? 0),
  );
  for (const [form, found] of sorted) {
    const word = /** @type {Word} */ (index.words.get(form));
    const meanings = found.meanings;
    groups[isSuffix(form) ? SUFFIX : found.layer].push({
      form,
      shorts: unique(meanings.map((m) => word.meanings[m].short)),
      meanings,
    });
  }
  return nonEmpty(MEANING_LAYERS.map((id, k) => layer(id, groups[k], LIMITS.meanings)));
}

/**
 * @param {string} form
 * @returns {boolean}
 */
function isSuffix(form) {
  return form.startsWith(SUFFIX_MARK);
}

/**
 * @param {number[]} a
 * @param {number[]} b
 * @returns {number}
 */
function compareKeys(a, b) {
  for (let k = 0; k < a.length; k++) if (a[k] !== b[k]) return a[k] - b[k];
  return 0;
}

// --- Helpers ---

/**
 * A layer with all its hits, of which the first `limit` are shown at first.
 * @template {Layer["id"]} I
 * @template H
 * @param {I} id
 * @param {H[]} hits
 * @param {number} limit
 * @returns {{id: I, hits: H[], shown: number}}
 */
function layer(id, hits, limit) {
  return { id, hits, shown: Math.min(limit, hits.length) };
}

/**
 * @param {Layer[]} layers
 * @returns {Layer[]}
 */
function nonEmpty(layers) {
  return layers.filter((l) => l.hits.length > 0);
}

/**
 * @param {string[]} items
 * @returns {string[]}
 */
function unique(items) {
  return [...new Set(items)];
}

/**
 * @param {string} a
 * @param {string} b
 * @returns {number}
 */
function compare(a, b) {
  return a < b ? -1 : a > b ? 1 : 0;
}

// --- For the view ---

/**
 * How many forms and sentences a result found, for the status line.
 * A glossed row counts when it found a form or a compound.
 * @param {SearchResult} result
 * @returns {{words: number, sentences: number}}
 */
export function counts(result) {
  let words = result.gloss.filter((row) => row.form !== null || row.parts.length > 0).length;
  let sentences = 0;
  for (const l of result.layers) {
    if (l.id === "sentences") sentences += l.hits.length;
    else words += l.hits.length;
  }
  return { words, sentences };
}

/**
 * A section with its neighbours in document order, or null if there is no such section.
 * @param {Index} index
 * @param {string} id
 * @returns {{section: SectionInfo, previous: SectionInfo | null, next: SectionInfo | null} | null}
 */
export function sectionNav(index, id) {
  const section = index.data.sections.find((s) => s.id === id);
  if (!section) return null;
  // neighbours stay within the section's own file
  const list = index.data.sections.filter((s) => s.file === section.file);
  const at = list.indexOf(section);
  return { section, previous: list[at - 1] ?? null, next: list[at + 1] ?? null };
}

/** The theme whose words the home page lists as particles. */
export const PARTICLES_THEME = "Частки";

/**
 * The home page lists: grammar sections grouped by number, pronunciation
 * sections, particles, suffixes by group with their sections, and the themes.
 * @param {Index} index
 * @param {string} unthemed Name of the group of forms without a theme.
 * @returns {HomeModel}
 */
export function homeModel(index, unthemed) {
  const { sections, themes, suffixes } = index.data;
  const particles = themes.find((t) => t.name === PARTICLES_THEME)?.words ?? [];
  /** @type {[string, string[]][]} */
  const groups = themes.map((t) => [t.name, t.words]);
  if (index.data.unthemed.length) groups.push([unthemed, index.data.unthemed]);
  return {
    grammar: groupSections(sections.filter((s) => s.file === "rules")),
    pronunciation: sections.filter((s) => s.file === "pronunciation"),
    particles: particles.flatMap((f) => wordHit(index, f) ?? []),
    suffixes: suffixGroups(index, suffixes),
    themes: groups,
  };
}

/**
 * Suffixes under their groups, in data order: a group starts where its name
 * first appears.
 * @param {Index} index
 * @param {Suffix[]} suffixes
 * @returns {SuffixGroup[]}
 */
function suffixGroups(index, suffixes) {
  /** @type {Map<string, SuffixGroup>} */
  const groups = new Map();
  for (const s of suffixes) {
    const group = groups.get(s.group) ?? { name: s.group, suffixes: [] };
    groups.set(s.group, group);
    group.suffixes.push({
      form: s.form,
      section: (s.section && sectionNav(index, s.section)?.section) || null,
    });
  }
  return [...groups.values()];
}

/**
 * Sections grouped by their number: `3a`, `3b` under `3`. A lettered section
 * without its numbered one, or a section without a number, stands alone.
 * @param {SectionInfo[]} sections
 * @returns {SectionGroup[]}
 */
export function groupSections(sections) {
  /** @type {SectionGroup[]} */
  const groups = [];
  /** @type {Map<string, SectionGroup>} */
  const byNumber = new Map();
  for (const section of sections) {
    const number = /^\d+/.exec(section.id)?.[0];
    const parent = number && number !== section.id ? byNumber.get(number) : undefined;
    if (parent) {
      parent.subsections.push(section);
      continue;
    }
    const group = { section, subsections: [] };
    groups.push(group);
    if (number === section.id) byNumber.set(number, group);
  }
  return groups;
}

/**
 * The suffix record of a form such as `-tai`, or null.
 * @param {Index} index
 * @param {string} form
 * @returns {Suffix | null}
 */
export function suffixOf(index, form) {
  const wanted = normalize(form);
  return index.data.suffixes.find((s) => normalize(s.form) === wanted) ?? null;
}

/**
 * The ending record of a formula part such as `-a`, or null: an ending has
 * no card, only the section that describes it.
 * @param {Index} index
 * @param {string} part
 * @returns {Ending | null}
 */
export function endingOf(index, part) {
  const wanted = normalize(part);
  return index.data.endings.find((e) => normalize(e.form) === wanted) ?? null;
}

/**
 * Sections a form is bold in; [] for any other key (no prototype lookups).
 * @param {Index} index
 * @param {string} form
 * @returns {string[]}
 */
export function mentionsOf(index, form) {
  const { mentions } = index.data;
  return Object.hasOwn(mentions, form) ? mentions[form] : [];
}
