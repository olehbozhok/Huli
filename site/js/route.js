// @ts-check
// Page addresses (pure): the hash routes and links to the reference on GitHub.

/**
 * - home: no hash, the themes;
 * - query: `#q=…`, a search;
 * - word: `#w=…`, the card of a form or a suffix;
 * - section: `#s=…`, a section of the reference.
 * @typedef {{kind: "home"}
 *   | {kind: "query", query: string}
 *   | {kind: "word", form: string}
 *   | {kind: "section", id: string}} Route
 */

const KEYS = /** @type {const} */ ({ q: "query", w: "word", s: "section" });

/** The grammar reference. */
export const RULES_FILE = "consolidated_rules.md";

/** The reference file of each kind of section (SectionInfo.file). */
export const SECTION_FILES = Object.freeze({
  rules: RULES_FILE,
  pronunciation: "pronunciation.md",
});

/**
 * Decode a URL component; a malformed `%` sequence is kept as written.
 * @param {string} text
 * @returns {string}
 */
export function decode(text) {
  try {
    return decodeURIComponent(text);
  } catch {
    return text;
  }
}

/**
 * The route of a location hash (`#w=lu%20doke`, with or without `#`).
 * An unknown or empty hash is the home page.
 * @param {string} hash
 * @returns {Route}
 */
export function parseHash(hash) {
  const body = hash.startsWith("#") ? hash.slice(1) : hash;
  const separator = body.indexOf("=");
  if (separator < 0) return { kind: "home" };
  const key = body.slice(0, separator);
  const value = decode(body.slice(separator + 1));
  if (!value.trim()) return { kind: "home" };
  if (key === "q") return { kind: KEYS.q, query: value };
  if (key === "w") return { kind: KEYS.w, form: value };
  if (key === "s") return { kind: KEYS.s, id: value };
  return { kind: "home" };
}

/**
 * The hash of a route: `#q=…`, `#w=…`, `#s=…`, or "" for home.
 * @param {Route} route
 * @returns {string}
 */
export function formatHash(route) {
  switch (route.kind) {
    case "query":
      return "#q=" + encodeURIComponent(route.query);
    case "word":
      return "#w=" + encodeURIComponent(route.form);
    case "section":
      return "#s=" + encodeURIComponent(route.id);
    default:
      return "";
  }
}

/**
 * Address of a form's card.
 * @param {string} form
 * @returns {string}
 */
export function wordHref(form) {
  return formatHash({ kind: "word", form });
}

/**
 * Address of a section.
 * @param {string} id
 * @returns {string}
 */
export function sectionHref(id) {
  return formatHash({ kind: "section", id });
}

/**
 * Whether an address is an absolute https:// URL (the only kind of
 * outside link the page builds).
 * @param {string} url
 * @returns {boolean}
 */
export function isHttps(url) {
  try {
    return new URL(url).protocol === "https:";
  } catch {
    return false;
  }
}

/**
 * Link to a line of a reference file on GitHub; `source` ends with a slash.
 * @param {string} source
 * @param {number} line
 * @param {keyof typeof SECTION_FILES} [file]
 * @returns {string}
 */
export function sourceHref(source, line, file = "rules") {
  return `${source}${SECTION_FILES[file]}?plain=1#L${line}`;
}
