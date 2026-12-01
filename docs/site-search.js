/* Site search and release link for the shared header.
   Reads api/v1/pages.json (pages + release ledger) and api/v1/search.json
   (solutions). No backend. Open with the Search button, "/" or Ctrl/Cmd+K. */
(function () {
  "use strict";
  var me = document.currentScript;
  var base = me ? me.src.replace(/docs\/site-search\.js(\?.*)?$/, "") : "";
  var bar = document.querySelector(".topbar");
  if (!bar) return;
  var nav = bar.querySelector(".nav") || bar;
  var data = null;

  function load() {
    if (data) return data;
    data = Promise.all([
      fetch(base + "api/v1/pages.json").then(function (r) { return r.json(); }),
      fetch(base + "api/v1/search.json").then(function (r) { return r.json(); }).catch(function () { return { solutions: [] }; })
    ]).then(function (both) {
      var items = both[0].pages.map(function (p) {
        return { href: base + p.path, title: p.title, desc: p.description, more: p.headings.join(" "), kind: "Page" };
      });
      (both[1].solutions || []).forEach(function (s) {
        items.push({ href: base + "solution.html?id=" + encodeURIComponent(s.slug), title: s.name, desc: s.headline,
          more: (s.industries || []).concat(s.personas || []).join(" "), kind: "Solution" });
      });
      return { items: items, page: both[0] };
    });
    return data;
  }

  function words(q) { return q.toLowerCase().split(/\s+/).filter(Boolean); }
  function score(item, ws) {
    var t = item.title.toLowerCase(), d = (item.desc || "").toLowerCase(), m = item.more.toLowerCase(), total = 0;
    for (var i = 0; i < ws.length; i++) {
      var w = ws[i], s = (t.indexOf(w) >= 0 ? 3 : 0) + (d.indexOf(w) >= 0 ? 2 : 0) + (m.indexOf(w) >= 0 ? 1 : 0);
      if (!s) return 0;
      total += s;
    }
    return total;
  }

  var style = document.createElement("style");
  style.textContent =
    ".site-search-btn,.site-release{font:inherit;font-size:.85rem;color:var(--cp-text-muted);background:none;border:1px solid var(--cp-border);border-radius:999px;padding:4px 12px;cursor:pointer;text-decoration:none;white-space:nowrap}" +
    ".site-search-btn:hover,.site-release:hover{color:var(--cp-text);border-color:var(--cp-border-strong)}" +
    ".site-search-dlg{border:1px solid var(--cp-border);border-radius:16px;background:var(--cp-surface);color:var(--cp-text);width:min(640px,92vw);padding:0}" +
    ".site-search-dlg::backdrop{background:rgba(0,0,0,.55)}" +
    ".site-search-dlg input{width:100%;box-sizing:border-box;font:inherit;font-size:1.05rem;padding:14px 16px;border:0;border-bottom:1px solid var(--cp-border);background:transparent;color:inherit;outline:none}" +
    ".site-search-dlg ol{list-style:none;margin:0;padding:6px;max-height:60vh;overflow:auto}" +
    ".site-search-dlg li a{display:block;padding:10px 12px;border-radius:10px;color:inherit;text-decoration:none}" +
    ".site-search-dlg li a:hover,.site-search-dlg li a:focus,.site-search-dlg li.on a{background:var(--cp-surface-soft);outline:none}" +
    ".site-search-dlg small{display:block;color:var(--cp-text-muted)}" +
    ".site-search-dlg .kind{float:right;font-size:.75rem;color:var(--cp-text-muted)}" +
    ".site-search-dlg .none{padding:14px 16px;color:var(--cp-text-muted)}";
  document.head.appendChild(style);

  var btn = document.createElement("button");
  btn.type = "button"; btn.className = "site-search-btn keep-mobile"; btn.textContent = "Search";
  btn.setAttribute("aria-keyshortcuts", "/ Control+K Meta+K");
  nav.appendChild(btn);

  var dlg = document.createElement("dialog");
  dlg.className = "site-search-dlg"; dlg.setAttribute("aria-label", "Search the library");
  dlg.innerHTML = '<input type="search" placeholder="Search pages and solutions" aria-label="Search"><ol role="listbox"></ol>';
  document.body.appendChild(dlg);
  var input = dlg.querySelector("input"), list = dlg.querySelector("ol"), pick = 0;

  function render() {
    var ws = words(input.value);
    load().then(function (d) {
      list.innerHTML = "";
      if (!ws.length) return;
      var hits = d.items.map(function (it) { return [score(it, ws), it]; })
        .filter(function (x) { return x[0] > 0; })
        .sort(function (a, b) { return b[0] - a[0]; }).slice(0, 12);
      if (!hits.length) { list.innerHTML = '<li class="none">No matches</li>'; return; }
      pick = 0;
      hits.forEach(function (h, i) {
        var li = document.createElement("li"), a = document.createElement("a"), k = document.createElement("span"), s = document.createElement("small");
        if (i === 0) li.className = "on";
        a.href = h[1].href; k.className = "kind"; k.textContent = h[1].kind;
        a.appendChild(k); a.appendChild(document.createTextNode(h[1].title));
        s.textContent = h[1].desc || ""; a.appendChild(s); li.appendChild(a); list.appendChild(li);
      });
    });
  }
  function open() { if (!dlg.open) { dlg.showModal(); input.select(); load(); } }
  btn.addEventListener("click", open);
  input.addEventListener("input", render);
  input.addEventListener("keydown", function (e) {
    var rows = list.querySelectorAll("li a");
    if (!rows.length) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      rows[pick].parentNode.className = "";
      pick = (pick + (e.key === "ArrowDown" ? 1 : rows.length - 1)) % rows.length;
      rows[pick].parentNode.className = "on"; rows[pick].scrollIntoView({ block: "nearest" });
    } else if (e.key === "Enter") { e.preventDefault(); location.href = rows[pick].href; }
  });
  dlg.addEventListener("click", function (e) { if (e.target === dlg) dlg.close(); });
  document.addEventListener("keydown", function (e) {
    var typing = /^(INPUT|TEXTAREA|SELECT)$/.test((e.target.tagName || "")) || e.target.isContentEditable;
    if ((e.key === "k" && (e.ctrlKey || e.metaKey)) || (e.key === "/" && !typing)) { e.preventDefault(); open(); }
  });

  load().then(function (d) {
    var r = d.page.release;
    if (!r) return;
    var a = document.createElement("a");
    a.className = "site-release"; a.href = d.page.changelog;
    a.textContent = "Released " + r.date; a.title = "What changed: " + r.title;
    nav.insertBefore(a, btn);
  }).catch(function () {});
})();
