"use strict";
const $ = s => document.querySelector(s);
const search = $("#search"), main = $("main"), nav = $("nav"), zoom = $("dialog");
let bridge, revision = "", state, interaction, cleanup;
window.rougeReaders = {};
function element(parent, tag, text = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  parent.append(node);
  return node;
}
function actions(parent, items) {
  for (const item of items) {
    const button = element(parent, "button", item.label);
    button.disabled = !item.enabled;
    button.setAttribute("aria-pressed", String(item.active));
    button.onclick = () => bridge.activate(revision, item.key);
  }
}
function selection() {
  const sel = window.getSelection();
  if (!sel.rangeCount || sel.isCollapsed || !main.contains(sel.anchorNode) || !main.contains(sel.focusNode)) return null;
  const range = sel.getRangeAt(0), prefix = document.createRange();
  prefix.selectNodeContents(main);
  prefix.setEnd(range.startContainer, range.startOffset);
  return [prefix.toString().length, range.toString()];
}
function restoreSelection(saved) {
  if (!saved) return;
  const [start, text] = saved;
  if (main.textContent.slice(start, start + text.length) !== text) return;
  const nodes = document.createTreeWalker(main, NodeFilter.SHOW_TEXT);
  const range = document.createRange();
  let offset = 0;
  while (nodes.nextNode()) {
    const node = nodes.currentNode, end = offset + node.length;
    if (offset <= start && start < end) range.setStart(node, start - offset);
    if (end >= start + text.length) {
      range.setEnd(node, start + text.length - offset);
      window.getSelection().removeAllRanges();
      window.getSelection().addRange(range);
      return;
    }
    offset = end;
  }
}
function remember() {
  if (!revision) return;
  state = {...state, query:search.value, scroll:window.scrollY, selection:selection(),
    expanded:Array.from(main.querySelectorAll("details[open]"), d => d.dataset.key)};
  bridge.remember(revision, JSON.stringify(state));
}
function filter() {
  const query = search.value.trim().toLowerCase();
  for (const section of main.querySelectorAll("section")) {
    const matches = section.querySelector("summary,h2").textContent.toLowerCase().includes(query);
    for (const card of section.querySelectorAll("article"))
      card.hidden = !matches && !card.textContent.toLowerCase().includes(query);
    section.hidden = !section.querySelector("article:not([hidden])");
  }
}
function render(raw) {
  const data = JSON.parse(raw);
  cleanup?.();
  cleanup = null;
  zoom.close(); zoom.querySelector("img").removeAttribute("src");
  main.replaceChildren(); nav.replaceChildren();
  revision = data.revision; state = data.state;
  interaction = window.rougeReaders[data.page?.interaction];
  $("header").hidden = Boolean(interaction);
  search.value = state.query;
  if (!data.page) return;
  if (interaction) {
    const active = revision;
    cleanup = interaction(main, data.page.payload, state.local || {}, {
      element,
      remember(local) {
        if (active !== revision) return;
        state.local = local;
        remember();
      },
      activate(key) { bridge.activate(active, key); },
      request(key, payload, callback) {
        bridge.request(active, key, JSON.stringify(payload), raw => {
          if (active === revision) callback(JSON.parse(raw));
        });
      },
      enlarge(image) { zoom.querySelector("img").src = image; zoom.showModal(); }
    });
    window.scrollTo(0, data.state.scroll);
    return;
  }
  element(main, "h1", data.page.title);
  actions(nav, data.page.actions);
  for (const section of data.page.sections) {
    const box = element(main, "section");
    const body = section.details ? element(box, "details") : box;
    if (section.details) {
      body.dataset.key = section.key;
      body.open = state.expanded.includes(section.key);
      body.ontoggle = remember;
    }
    element(body, section.details ? "summary" : "h2", section.title);
    const grid = element(body, "div");
    for (const card of section.cards) {
      const article = element(grid, "article");
      if (card.title) element(article, "strong", card.title);
      if (card.image) {
        const image = element(article, "img");
        image.alt = card.title;
        image.src = "rouge://asset/" + card.image;
        image.onclick = () => { zoom.querySelector("img").src = image.src; zoom.showModal(); };
      }
      if (card.text) {
        const body = element(article, "p");
        let last = 0;
        for (const match of card.text.matchAll(/^【[^】\n]+】/gm)) {
          if (match.index > last) body.append(card.text.slice(last, match.index));
          element(body, "strong", match[0]);
          last = match.index + match[0].length;
        }
        if (last < card.text.length) body.append(card.text.slice(last));
      }
      actions(article, card.actions);
    }
  }
  filter();
  restoreSelection(data.state.selection);
  const restore = () => {
    if (revision !== data.revision) return;
    window.scrollTo(0, data.state.scroll);
    if (!data.focus) return;
    for (const node of main.querySelectorAll("h2,summary,strong,p")) {
      const start = node.textContent.indexOf(data.focus);
      if (start < 0) continue;
      const details = node.closest("details");
      if (details) details.open = true;
      const range = document.createRange();
      const nodes = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
      let remaining = start;
      while (nodes.nextNode() && nodes.currentNode.length <= remaining)
        remaining -= nodes.currentNode.length;
      range.setStart(nodes.currentNode, remaining);
      range.collapse(true);
      window.scrollBy(0, range.getBoundingClientRect().top - $("header").offsetHeight - 12);
      break;
    }
  };
  restore();
  Promise.allSettled(Array.from(main.querySelectorAll("img"), i => i.decode())).then(restore);
}
zoom.querySelector("button").onclick = () => zoom.close();
search.oninput = () => { filter(); remember(); };
window.addEventListener("scroll", remember);
document.addEventListener("selectionchange", remember);
window.addEventListener("DOMContentLoaded", () => new QWebChannel(qt.webChannelTransport, channel => {
  bridge = channel.objects.rougeBridge;
  bridge.changed.connect(render);
  bridge.ready();
}));
