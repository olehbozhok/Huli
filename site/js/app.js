// @ts-check
// Entry point: loads the data, keeps the address in step with the page, handles input.

import { formatHash, parseHash } from "./route.js";
import { SCHEMA, buildIndex, counts, search, spellingOf } from "./search.js";
import { normalize } from "./text.js";
import {
  TEXT,
  renderHome,
  renderMessage,
  renderResult,
  renderSection,
  renderWord,
  statusText,
} from "./view.js";

/** @typedef {import('./types.js').Index} Index */
/** @typedef {import('./route.js').Route} Route */

const DATA_URL = "data.json";
const SECTIONS_URL = "sections.json";

/**
 * @template {HTMLElement} T
 * @param {string} id
 * @param {new () => T} type
 * @returns {T}
 */
function byId(id, type) {
  const node = document.getElementById(id);
  if (!(node instanceof type)) throw new Error(`#${id} is missing`);
  return node;
}

const content = byId("content", HTMLElement);
const status = byId("status", HTMLElement);
const form = byId("search", HTMLFormElement);
const input = byId("q", HTMLInputElement);
const revision = byId("revision", HTMLElement);

/** @type {Index | null} */
let index = null;
/** @type {Promise<Record<string, string>> | null} */
let sections = null;
/** The hash the page shows now; events for it are ignored. */
let shown = "";

/** Wait before the status line tells the count, so that typing is not read out letter by letter. */
const STATUS_DELAY = 400;
/** @type {ReturnType<typeof setTimeout> | undefined} */
let statusTimer;

/**
 * Set the status line (an aria-live region); with `delay`, only if nothing
 * else is said meanwhile.
 * @param {string} text
 * @param {number} [delay]
 */
function say(text, delay = 0) {
  clearTimeout(statusTimer);
  if (delay > 0) {
    statusTimer = setTimeout(() => {
      status.textContent = text;
    }, delay);
  } else {
    status.textContent = text;
  }
}

/**
 * Fetch JSON, checking with the server for a newer copy (ETag) every time.
 * @param {string} url
 * @returns {Promise<unknown>}
 */
async function fetchJson(url) {
  const response = await fetch(url, { cache: "no-cache" });
  if (!response.ok) throw new Error(`${url}: HTTP ${response.status}`);
  return response.json();
}

/**
 * A message that needs the visitor: announced at once, focus on its button.
 * @param {string} message
 * @param {{label: string, action: () => void}} button
 */
function alertMessage(message, button) {
  say("");
  renderMessage(content, message, button, true)?.focus();
}

async function start() {
  renderMessage(content, TEXT.loading);
  say(TEXT.loading);
  /** @type {import('./types.js').Data} */
  let data;
  try {
    data = /** @type {import('./types.js').Data} */ (await fetchJson(DATA_URL));
  } catch (error) {
    console.error(error);
    alertMessage(TEXT.networkError, { label: TEXT.retry, action: start });
    return;
  }
  if (!data || data.schema !== SCHEMA) {
    alertMessage(TEXT.updated, { label: TEXT.reload, action: () => location.reload() });
    return;
  }
  index = buildIndex(data);
  revision.textContent = TEXT.revision(data.revision);
  say("");
  show(location.hash, false);
}

/**
 * The sections HTML, fetched once; a failed fetch is tried again next time.
 * @returns {Promise<Record<string, string>>}
 */
function loadSections() {
  if (!sections) {
    sections = /** @type {Promise<Record<string, string>>} */ (fetchJson(SECTIONS_URL));
    sections.catch(() => {
      sections = null;
    });
  }
  return sections;
}

/**
 * Show the page of a hash.
 * @param {string} hash
 * @param {boolean} moveFocus Move focus to the heading (after navigation, not on load).
 */
function show(hash, moveFocus) {
  if (!index) return;
  shown = hash;
  const route = parseHash(hash);
  if (route.kind !== "query") say("");
  switch (route.kind) {
    case "query":
      if (normalize(input.value) !== normalize(route.query)) input.value = route.query;
      document.title = `${route.query} — ${TEXT.title}`;
      settle(showQuery(index, route.query), moveFocus);
      return;
    case "word": {
      const word = normalize(route.form);
      input.value = "";
      document.title = `${spellingOf(index, word)} — ${TEXT.title}`;
      settle(renderWord(content, index, word), moveFocus);
      return;
    }
    case "section":
      input.value = "";
      document.title = `${route.id} — ${TEXT.title}`;
      showSection(index, route.id, moveFocus);
      return;
    default:
      input.value = "";
      document.title = TEXT.title;
      settle(renderHome(content, index), moveFocus);
  }
}

/**
 * Render the result of a query; return its heading, or null if search failed.
 * @param {Index} current
 * @param {string} query
 * @returns {HTMLElement | null}
 */
function showQuery(current, query) {
  try {
    const result = search(current, query);
    const title = renderResult(content, current, result);
    say(result.mode === "empty" ? "" : statusText(counts(result)), STATUS_DELAY);
    return title;
  } catch (error) {
    console.error(error);
    say("");
    renderMessage(content, TEXT.searchError, null, true);
    return null;
  }
}

/**
 * @param {Index} current
 * @param {string} id
 * @param {boolean} moveFocus
 */
function showSection(current, id, moveFocus) {
  const hash = shown;
  const loading = renderSection(content, current, id, { status: "loading" });
  settle(loading.heading, moveFocus);
  say(TEXT.loadingSection);
  /**
   * Replace the loading state; focus follows only if it was on the old heading
   * or nowhere, so that a visitor who moved on keeps their place.
   * @param {import('./view.js').SectionState} state
   */
  const replace = (state) => {
    if (shown !== hash) return; // the user went elsewhere meanwhile
    const active = document.activeElement;
    const free = !active || active === document.body || active === loading.heading;
    const done = renderSection(content, current, id, state);
    say("");
    if (moveFocus && free) (done.retry ?? done.heading).focus();
    else if (done.retry && free) done.retry.focus();
  };
  loadSections().then(
    (html) => replace({ status: "ready", html: Object.hasOwn(html, id) ? html[id] : undefined }),
    (error) => {
      console.error(error);
      replace({ status: "error", retry: () => showSection(current, id, true) });
    },
  );
}

/**
 * After navigation: back to the top, focus on the new heading.
 * @param {HTMLElement | null} title
 * @param {boolean} moveFocus
 */
function settle(title, moveFocus) {
  if (!moveFocus) return;
  window.scrollTo(0, 0);
  title?.focus();
}

/** The address without a hash, relative, for the home page. */
function homeAddress() {
  return location.pathname + location.search;
}

function onInput() {
  if (!index) return;
  /** @type {Route} */
  const route = input.value.trim() ? { kind: "query", query: input.value } : { kind: "home" };
  const hash = formatHash(route);
  const address = hash || homeAddress();
  // Typing replaces the entry of the current search; the first letter typed on
  // a card or a section adds an entry, so that Back returns to it.
  if (parseHash(shown).kind === "query") history.replaceState(null, "", address);
  else history.pushState(null, "", address);
  shown = hash;
  if (route.kind === "query") {
    showQuery(index, route.query); // focus stays in the input
    document.title = `${route.query} — ${TEXT.title}`;
  } else {
    show("", false);
  }
}

function onNavigate() {
  if (location.hash === shown) return;
  show(location.hash, true);
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  input.blur(); // hides the keyboard on a phone
});
input.addEventListener("input", onInput);
window.addEventListener("hashchange", onNavigate);
window.addEventListener("popstate", onNavigate);

start();
