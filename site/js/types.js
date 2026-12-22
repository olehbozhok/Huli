// @ts-check
// Types of the page data (data.json, written by huli_dict/build.py), the search
// index and the search result. This module has no code; import the types with
// `@typedef {import('./types.js').Name} Name`.

/**
 * A piece of a meaning or a note: text, or a Huli word that has a card, as it is
 * shown (`Hou Aro`); normalized, it is the key of the card.
 * @typedef {{t: string} | {w: string}} Run
 */

/**
 * One dictionary row of a form.
 * @typedef {object} Meaning
 * @property {Run[]} uk Meaning as text and word runs.
 * @property {string} short Short meaning for the glosser.
 * @property {string} place Place in the reference (`11.days`, `5.text`, `8`).
 * @property {string} section Section the place belongs to (`11`, `5`, `8`).
 * @property {string | null} theme Theme of section 14.
 * @property {number | null} [n] Position of the row in its place, null for a row ordered by the
 *   alphabet (`-` in the dictionary). The page does not use it: `words` come in document order.
 * @property {string | null} [pos] Part of speech: дієслово, стан, іменник, число…
 * @property {Run[] | null} note Comment on the row; with `nosuf`, why the suffixes do not apply.
 * @property {string[]} nosuf Suffixes that do not apply to the word.
 */

/**
 * All meanings of one form.
 * @typedef {object} Word
 * @property {string} form Lowercase form, the key of the card (`dubatai`, `lu doke`).
 * @property {string} spelling The form as the dictionary writes it (`Hou Aro`).
 * @property {string | null} stress Stressed spelling (`dubatAi`); null when not known yet
 *   or for a phrase.
 * @property {string | null} reading Latin reading with stressed vowels in uppercase.
 * @property {string | null} ipa IPA; null when a letter has no sound yet.
 * @property {string[] | null} from Formula parts (`["duba", "-tai"]`), null if not derived.
 * @property {Meaning[]} meanings
 */

/**
 * A suffix; data.json lists the suffixes group by group.
 * @typedef {object} Suffix
 * @property {string} form With the leading dash (`-tai`).
 * @property {string | null} section
 * @property {string} group Its group of section 11d (`Річ`, `Стан`).
 */

/**
 * An ending: the last part of a formula that is not a suffix (`-a` of the
 * ordinal numbers). It has no card; a formula links it to its section.
 * @typedef {object} Ending
 * @property {string} form With the leading dash (`-a`).
 * @property {string} section
 */

/**
 * @typedef {object} Theme
 * @property {string} name
 * @property {string[]} words Forms.
 */

/**
 * The reference file a section comes from: consolidated_rules.md or pronunciation.md.
 * @typedef {"rules" | "pronunciation"} SectionFile
 */

/**
 * @typedef {object} SectionInfo
 * @property {string} id Section number (`11c`); in pronunciation.md `p5`, or
 *   `p-<slug>` for a heading without a number.
 * @property {string} title Plain title.
 * @property {string} anchor Anchor of the heading in its file on GitHub.
 * @property {SectionFile} file
 */

/**
 * @typedef {"example" | "phrase" | "dialog"} SentenceKind
 */

/**
 * @typedef {object} Sentence
 * @property {string} huli
 * @property {string} uk
 * @property {string} section
 * @property {number} line
 * @property {SentenceKind} kind
 */

/**
 * The data.json object.
 * @typedef {object} Data
 * @property {number} schema
 * @property {string} revision
 * @property {string} source URL prefix of the reference files.
 * @property {Word[]} words
 * @property {Suffix[]} suffixes In group order.
 * @property {Ending[]} endings
 * @property {Theme[]} themes
 * @property {string[]} unthemed Forms without a theme.
 * @property {SectionInfo[]} sections
 * @property {Sentence[]} sentences
 * @property {Record<string, string[]>} mentions Form -> sections where it is bold.
 */

// --- Word card ---

/**
 * The notes of a word, each once.
 * @typedef {object} CardNotes
 * @property {(Run[] | null)[]} meanings Per meaning, the note to show under it.
 * @property {Run[][]} suffixes Why some suffixes do not apply, one item per reason.
 */

// --- Search index ---

/**
 * Tokens of one meaning, for the search by Ukrainian words. Text in
 * parentheses is a note, searched after the rest; a reference to a section
 * (`(розділ 11)`) is not searched at all.
 * @typedef {object} MeaningEntry
 * @property {string} form
 * @property {number} meaning Index of the meaning in the word.
 * @property {string[]} tokens Tokens outside parentheses.
 * @property {string[]} stems Their stems (uk.js), Latin and digit tokens as they are.
 * @property {(readonly string[])[]} lemmas Dictionary forms of each token (uk.js).
 * @property {string[]} notes Tokens of the notes.
 * @property {string[]} noteStems
 * @property {(readonly string[])[]} noteLemmas
 */

/**
 * Everything search needs, built once by buildIndex.
 * @typedef {object} Index
 * @property {Data} data
 * @property {Map<string, Word>} words Form -> word.
 * @property {Map<string, number>} order Form -> position in the dictionary.
 * @property {string[]} forms Every form, in dictionary order.
 * @property {string[][]} phrases Forms of several words as tokens, longest first.
 * @property {string[]} suffixes Suffix letters without the dash, longest first.
 * @property {string[]} endings Ending letters without the dash, longest first.
 * @property {Map<string, string[]>} derived Part (form or `-suffix`) -> forms whose `from` uses it.
 * @property {Map<string, number>} depth Form -> derivation steps from its roots: through
 *   `from` (`iri` 0, `iritai` 1, `iritaista` 2); a fixed phrase is one step above its
 *   deepest word (`rakto boma` 1).
 * @property {Map<string, string>} numerals Number word (`pos` число) -> its section.
 * @property {MeaningEntry[]} meanings
 * @property {string[][]} sentenceTokens Tokens of each sentence's Huli text.
 * @property {Map<string, number[]>} sentencesByToken Token -> indexes of the sentences
 *   with it; a sentence repeated with the same Huli text is listed once, at its first place.
 */

// --- Search result ---

/**
 * A form with its short meanings (unique, in meaning order).
 * @typedef {object} WordHit
 * @property {string} form
 * @property {string[]} shorts
 */

/**
 * @typedef {WordHit & {distance: number}} SimilarHit
 */

/**
 * A numbered section of the rules with its lettered subsections (`3`: `3a`, `3b`).
 * @typedef {object} SectionGroup
 * @property {SectionInfo} section
 * @property {SectionInfo[]} subsections
 */

/**
 * A suffix with the section that describes it.
 * @typedef {object} SuffixEntry
 * @property {string} form With the dash.
 * @property {SectionInfo | null} section
 */

/**
 * A group of suffixes for the home page.
 * @typedef {object} SuffixGroup
 * @property {string} name
 * @property {SuffixEntry[]} suffixes
 */

/**
 * What the home page lists: the way into the grammar, the pronunciation,
 * the particles, the suffixes and the vocabulary by theme.
 * @typedef {object} HomeModel
 * @property {SectionGroup[]} grammar Sections of consolidated_rules.md.
 * @property {SectionInfo[]} pronunciation Sections of pronunciation.md.
 * @property {WordHit[]} particles Words of the theme «Частки», by the Huli alphabet.
 * @property {SuffixGroup[]} suffixes Suffixes by group, in data order.
 * @property {[string, string[]][]} themes Theme name and forms; the forms without
 *   a theme come last, under `unthemed`, when there are any.
 */

/**
 * A word in a family tree, with the words made from it.
 * @typedef {object} FamilyNode
 * @property {string} form
 * @property {string[]} shorts
 * @property {string[] | null} from Its formula (`["stul", "-kano"]`); null for a root.
 * @property {boolean} current Whether it is the word of the card.
 * @property {FamilyNode[]} children In dictionary order.
 */

/**
 * The words related to a form through `from`, and look-alikes without a formula.
 * @typedef {object} Family
 * @property {string[]} roots Ancestors with no known parent, in dictionary order.
 * @property {FamilyNode[]} tree One tree per root.
 * @property {WordHit[]} similar Look-alikes with no formula in `from`, outside the
 *   tree, no suffixes or phrases: forms starting with a root or the form, and (when the
 *   form has no formula) shorter forms it starts with and the word after
 *   them. A start of 4+ letters suffices; of 3, only when the rest is a word.
 */

/**
 * A form found by its meaning; `meanings` are the indexes of the meanings that matched.
 * @typedef {WordHit & {meanings: number[]}} MeaningHit
 */

/**
 * One step of a decomposition: the form after adding a suffix.
 * @typedef {object} Step
 * @property {string} form
 * @property {boolean} known Whether the form is in the dictionary.
 * @property {string[]} shorts Short meanings when known.
 */

/**
 * A word read as a known base plus suffixes: dubataipin = duba + -tai + -pin.
 * @typedef {object} Decomposition
 * @property {WordHit} base The deepest known base.
 * @property {string[]} suffixes With dashes, in the order they are added; the last may be
 *   an ending (`-a`).
 * @property {Step[]} steps One per suffix; the last is the whole word.
 * @property {boolean} alsoReads True when the word itself is in the dictionary.
 */

/**
 * A word read as two or three known forms written together: dudek = du + dek.
 * @typedef {object} Compound
 * @property {WordHit[]} parts
 */

/**
 * @typedef {object} SentenceHit
 * @property {number} index Index in data.sentences.
 * @property {Sentence} sentence
 */

/**
 * Layers of a result, each with all its hits; `shown` of them are shown at first.
 * - exact: the form equals the query;
 * - suffix: the query is a known suffix (`-pin`);
 * - decomposition: the query read as base + suffixes;
 * - compound: the query read as known forms written together;
 * - near: base + suffixes after correcting a letter or two (`dubatapin`);
 * - similar: forms at a small edit distance;
 * - prefix: forms that start with the query;
 * - sentences: sentences with the query words;
 * - uk-meaning: meanings that are the query;
 * - uk-root: the root a verb leads to (`побачити`: **vidi**), through a prefix cut off
 *   or through the derived words whose meanings have the verb;
 * - uk-word / uk-stem / uk-prefix / uk-fuzzy: meanings with every query word, by the
 *   weakest match: the word, its stem or its dictionary form (uk.js); a related stem;
 *   a word starting with it; a stem one letter off;
 * - uk-partial: meanings with only some of the query words;
 * - uk-note: meanings with the words only in a note in parentheses;
 * - uk-bare: meanings with a query word only without its verb prefix (`побачити`: бачити);
 * - uk-suffix: suffixes, after every word, however they were found.
 * @typedef {{id: "exact" | "suffix" | "prefix", hits: WordHit[], shown: number}
 *   | {id: "similar", hits: SimilarHit[], shown: number}
 *   | {id: "decomposition" | "near", hits: Decomposition[], shown: number}
 *   | {id: "compound", hits: Compound[], shown: number}
 *   | {id: "sentences", hits: SentenceHit[], shown: number}
 *   | {id: "uk-meaning" | "uk-root" | "uk-word" | "uk-stem" | "uk-prefix" | "uk-fuzzy" | "uk-partial"
 *      | "uk-note" | "uk-bare" | "uk-suffix", hits: MeaningHit[], shown: number}} Layer
 */

/**
 * @typedef {Layer["id"]} LayerId
 */

/**
 * How a word of the query was glossed; `compound`, `near` and `similar` are guesses.
 * @typedef {"phrase" | "exact" | "decomposition" | "compound" | "near" | "similar" | "none"}
 *   GlossMatch
 */

/**
 * One row of the glosser: query words -> form [+ suffixes] -> short meanings.
 * @typedef {object} GlossItem
 * @property {string} text The query words this row covers.
 * @property {string | null} form The form found: for a decomposition its deepest known
 *   step (`dubatai` of `dubataipin`); null when nothing was found or for a compound.
 * @property {GlossMatch} match
 * @property {string[]} shorts Short meanings of `form`.
 * @property {string[]} suffixes Suffixes added to `form` (`["-pin"]`); the last may be an
 *   ending (`["-a"]`).
 * @property {WordHit[]} parts The forms of a compound.
 * @property {GlossItem[]} alternative For a phrase: its words glossed one by one.
 */

/**
 * - empty: nothing to search;
 * - word: one Latin word;
 * - gloss: several Latin words;
 * - meaning: Cyrillic or digits, searched among the meanings.
 * @typedef {"empty" | "word" | "gloss" | "meaning"} SearchMode
 */

/**
 * @typedef {object} SearchResult
 * @property {string} query The normalized query.
 * @property {string[]} terms Its tokens (Latin look-alikes converted), for highlighting.
 * @property {SearchMode} mode
 * @property {Layer[]} layers Non-empty layers in display order.
 * @property {GlossItem[]} gloss Rows of the glosser (mode `gloss` only).
 * @property {string | null} numbers Section on numbers, when the query is a number made of
 *   number words or has such a word (`dudek`, `mil nautsent`, `20`).
 */

export {};
