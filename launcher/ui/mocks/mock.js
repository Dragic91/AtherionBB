/* Clickable static mock shared by directions A, B and C (P16.2). Same data (fake-data.js),
 * same skeleton (LAUNCHER.md §7); each direction restyles it with its own CSS and, for B and
 * C, a different Home centre. No framework, no network, opens from file://. */
(function () {
  var F = window.BB_FAKE;
  var RUNES = window.BB_RUNES || [];
  var DIR = document.body.getAttribute("data-direction"); // "A" | "B" | "C"
  var state = { page: "home", profile: "pristine", play: "UpdateAvailable", progress: 0, phase: null, started: 0, timer: null };
  var reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function el(tag, attrs, kids) {
    var e = document.createElement(tag);
    for (var k in attrs || {}) {
      if (k === "text") e.textContent = attrs[k];
      else if (k === "html") e.innerHTML = attrs[k];
      else if (k.slice(0, 2) === "on") e.addEventListener(k.slice(2), attrs[k]);
      else e.setAttribute(k, attrs[k]);
    }
    (kids || []).forEach(function (c) { if (c) e.appendChild(c); });
    return e;
  }
  var SVGNS = "http://www.w3.org/2000/svg";
  function svg(tag, attrs, kids) {
    var e = document.createElementNS(SVGNS, tag);
    for (var k in attrs || {}) e.setAttribute(k, attrs[k]);
    (kids || []).forEach(function (c) { if (c) e.appendChild(c); });
    return e;
  }
  function crest() {
    return svg("svg", { viewBox: "0 0 64 64", class: "crest", "aria-hidden": "true" }, [
      svg("path", { d: "M32 3 L57 15 L57 41 L32 61 L7 41 L7 15 Z", class: "crest-shield" }),
      svg("path", { d: "M17 22 H47 L43 28 H37 V33 L42 38 H22 L27 33 V28 H21 Z", class: "crest-anvil" }),
      svg("path", { d: "M23 43 L32 50 L41 43", class: "crest-beard" })
    ]);
  }

  // ---------------------------------------------------------------- play state machine
  var LABELS = {
    UpdateAvailable: "Update (" + F.release.sizeUpdate + ")",
    Updating: "Pause",
    Paused: "Resume",
    Ready: "Play",
    GameRunning: "Running"
  };
  function phaseAt(p) {
    var acc = 0;
    for (var i = 0; i < F.progress.phases.length; i++) {
      acc += F.progress.phases[i].share;
      if (p <= acc + 1e-9) return F.progress.phases[i];
    }
    return F.progress.phases[F.progress.phases.length - 1];
  }
  function tick() {
    state.progress = Math.min(1, state.progress + 0.012);
    state.phase = phaseAt(state.progress).id;
    if (state.progress >= 1) {
      clearInterval(state.timer);
      state.timer = null;
      state.play = "Ready";
      document.body.classList.add("just-ready");
      setTimeout(function () { document.body.classList.remove("just-ready"); }, 900);
    }
    render();
  }
  function onPlay() {
    if (state.play === "UpdateAvailable" || state.play === "Paused") {
      state.play = "Updating";
      if (!state.timer) state.timer = setInterval(tick, 80);
    } else if (state.play === "Updating") {
      state.play = "Paused";
      clearInterval(state.timer);
      state.timer = null;
    } else if (state.play === "Ready") {
      state.play = "GameRunning";
      state.started = Date.now();
      setTimeout(function () { state.play = "Ready"; render(); }, 4000);
    }
    render();
  }
  function playButton(cls) {
    var b = el("button", {
      class: "play " + (cls || "") + " state-" + state.play,
      onclick: onPlay,
      "aria-label": LABELS[state.play]
    });
    b.appendChild(el("span", { class: "play-label", text: LABELS[state.play] }));
    if (state.play === "GameRunning") b.disabled = true;
    return b;
  }
  function pct() { return Math.round(state.progress * 100); }
  function statusText() {
    if (state.play === "Updating" || state.play === "Paused") {
      var ph = F.progress.phases.filter(function (p) { return p.id === state.phase; })[0];
      var mb = Math.round((state.progress * F.progress.totalBytes) / 1048576);
      return (ph ? ph.label : "Starting") + " · " + pct() + " % · " + mb + " / 184 MB";
    }
    if (state.play === "GameRunning") return "Game running · " + Math.round((Date.now() - state.started) / 1000) + " s";
    if (state.play === "Ready") return "Up to date";
    return "Update available";
  }

  // ---------------------------------------------------------------- centre pieces
  function runeDial() {
    var lit = Math.round(state.progress * 24);
    if (state.play === "Ready" || state.play === "GameRunning") lit = 24;
    var g = svg("svg", { viewBox: "-160 -160 320 320", class: "dial-svg", "aria-hidden": "true" });
    g.appendChild(svg("circle", { r: 150, class: "dial-outer" }));
    g.appendChild(svg("circle", { r: 118, class: "dial-track" }));
    var ring = svg("g", { class: "dial-runes" });
    for (var i = 0; i < 24; i++) {
      var phaseOf = i / 24 < 0.7 ? "download" : i / 24 < 0.9 ? "verify" : "apply";
      var a = (i / 24) * 360;
      var r = svg("g", { transform: "rotate(" + a + ") translate(0 -134) scale(1.1) translate(-5 -9)", class: "rune " + (i < lit ? "lit lit-" + phaseOf : "") });
      r.appendChild(svg("path", { d: RUNES[i] || "M5 0 L5 18" }));
      ring.appendChild(r);
    }
    g.appendChild(ring);
    var inner = svg("g", { class: "dial-inner" });
    inner.appendChild(svg("circle", { r: 96, class: "dial-face" }));
    for (var k = 0; k < 12; k++) {
      inner.appendChild(svg("line", { x1: 0, y1: -96, x2: 0, y2: -84, transform: "rotate(" + k * 30 + ")", class: "dial-notch" }));
    }
    g.appendChild(inner);
    var wrap = el("div", { class: "dial" + (state.play === "Ready" ? " ready" : "") }, [g]);
    wrap.appendChild(el("div", { class: "dial-center" }, [playButton("dial-play")]));
    return el("div", { class: "dial-wrap" }, [wrap, el("div", { class: "dial-status", text: statusText() })]);
  }
  function tablets() {
    return el("section", { class: "tablets", "aria-label": "News" }, F.news.map(function (n) {
      return el("article", { class: "tablet cat-" + n.category, tabindex: "0" }, [
        el("div", { class: "tablet-meta", text: n.date + " · " + n.category }),
        el("h3", { text: n.title }),
        el("p", { text: n.body })
      ]);
    }));
  }
  function homeA() {
    return el("div", { class: "home-a" }, [
      el("div", { class: "hero", role: "img", "aria-label": "Forge hall" }, [el("div", { class: "embers" })]),
      el("h2", { class: "section-title", text: "News" }),
      tablets()
    ]);
  }
  function homeB() {
    return el("div", { class: "home-b" }, [runeDial(), tablets()]);
  }
  function homeC() {
    var left = el("div", { class: "page-left" }, [el("h2", { class: "section-title", text: "Expedition journal" })].concat(
      F.news.map(function (n) {
        return el("article", { class: "entry" }, [
          el("div", { class: "margin-date", text: n.date }),
          el("div", {}, [el("h3", { text: n.title }), el("p", { text: n.body })])
        ]);
      })));
    var route = svg("svg", { viewBox: "0 0 300 60", class: "route", "aria-hidden": "true" }, [
      svg("path", { d: "M10 45 C60 5 110 55 160 25 S260 10 290 30", class: "route-bg" }),
      svg("path", { d: "M10 45 C60 5 110 55 160 25 S260 10 290 30", class: "route-ink", pathLength: "100", "stroke-dasharray": "100", "stroke-dashoffset": String(100 - (state.play === "Ready" || state.play === "GameRunning" ? 100 : pct())) })
    ]);
    var right = el("div", { class: "page-right" }, [
      el("h2", { class: "section-title", text: "The realm" }),
      el("div", { class: "map" }, [
        el("div", { class: "pin" + (F.realm.online ? " online" : ""), text: "⚑" }),
        el("div", { class: "map-label", text: F.realm.name })
      ]),
      route,
      el("div", { class: "route-label", text: statusText() }),
      playButton("seal")
    ]);
    return el("div", { class: "book" }, [left, el("div", { class: "spine" }), right]);
  }

  // ---------------------------------------------------------------- pages
  function newsPage() {
    return el("div", { class: "page-news" }, [el("h2", { class: "section-title", text: "News" }), tablets()]);
  }
  function addonsPage() {
    var list = el("div", { class: "addon-list" }, F.addons.map(function (a) {
      var cb = el("input", { type: "checkbox", id: "ad-" + a.id });
      cb.checked = !!a.enabled;
      if (a.core) cb.disabled = true;
      return el("label", { class: "addon", for: "ad-" + a.id }, [
        cb,
        el("div", {}, [el("strong", { text: a.title }), el("span", { class: "muted", text: " · " + a.category }), el("p", { text: a.description })])
      ]);
    }));
    var yours = el("div", { class: "addon-list" }, F.yourAddons.map(function (a) {
      return el("div", { class: "addon readonly" }, [el("strong", { text: a.title }), el("span", { class: "muted", text: " · " + a.folder + " v" + a.version })]);
    }));
    return el("div", { class: "page-addons" }, [
      el("h2", { class: "section-title", text: "Addons" }), list,
      el("h2", { class: "section-title", text: "Your addons" }), yours
    ]);
  }
  function settingsPage() {
    function row(label, input) { return el("label", { class: "setting" }, [el("span", { text: label }), input]); }
    function sel(opts, v) {
      var s = el("select", {}, opts.map(function (o) { var x = el("option", { value: o, text: o }); if (o === v) x.selected = true; return x; }));
      return s;
    }
    function chk(v) { var c = el("input", { type: "checkbox" }); c.checked = v; return c; }
    return el("div", { class: "page-settings" }, [
      el("h2", { class: "section-title", text: "Settings" }),
      row("After the game starts", sel(["close", "minimize", "tray", "keep-open"], "minimize")),
      row("Release channel", sel(["stable", "test"], "stable")),
      row("Parallel downloads", sel(["1", "2", "4", "8"], "4")),
      row("Reduced motion", sel(["system", "on", "off"], "system")),
      row("Ascension HD patches", chk(true)),
      row("Fix stale realmlist in Config.wtf", chk(true)),
      row("Clear cache on launch", chk(false))
    ]);
  }
  function accountPage() {
    return el("div", { class: "page-account" }, [
      el("h2", { class: "section-title", text: "Account" }),
      el("p", { text: "Signed in as " + F.account.name + " · " + F.account.characters + " characters" }),
      el("button", { class: "secondary", text: "Sign out" })
    ]);
  }

  // ---------------------------------------------------------------- frame
  function titlebar() {
    var seg = el("div", { class: "segmented", role: "tablist", "aria-label": "Profile" }, F.profiles.map(function (p) {
      return el("button", {
        role: "tab", "aria-selected": String(state.profile === p.id), class: state.profile === p.id ? "on" : "",
        text: p.label, onclick: function () { state.profile = p.id; render(); }
      });
    }));
    return el("header", { class: "titlebar" }, [
      el("div", { class: "brand" }, [crest(), el("div", {}, [el("div", { class: "wordmark", text: "BRONZEBEARD" }), el("div", { class: "subline", text: "Warcraft Reborn" })])]),
      seg,
      el("button", { class: "account", text: F.account.name + " ▾", onclick: function () { state.page = "account"; render(); } }),
      el("div", { class: "winbtns", "aria-hidden": "true" }, [el("span", { text: "–" }), el("span", { text: "□" }), el("span", { text: "×" })])
    ]);
  }
  function rail() {
    var items = [["home", "Home"], ["news", "News"], ["addons", "Addons"], ["settings", "Settings"]];
    return el("nav", { class: "rail", "aria-label": "Pages" }, items.map(function (it) {
      return el("button", { class: "rail-item" + (state.page === it[0] ? " on" : ""), "aria-current": state.page === it[0] ? "page" : "false", text: it[1], onclick: function () { state.page = it[0]; render(); } });
    }));
  }
  function side() {
    var r = F.realm;
    return el("aside", { class: "side" }, [
      el("div", { class: "beacon" + (r.online ? " online" : "") }, [
        el("div", { class: "beacon-stone", "aria-hidden": "true" }),
        el("div", {}, [
          el("div", { class: "side-title", text: "Realm" }),
          el("div", { class: "realm-name", text: r.name }),
          el("div", { class: "realm-state", text: (r.online ? "● Online · " + r.playersOnline + " players" : "○ Offline") }),
          el("div", { class: "muted", text: "uptime " + r.uptime + " · " + r.endpoint })
        ])
      ]),
      el("div", { class: "whatsnew" }, [el("div", { class: "side-title", text: "What's new in " + F.release.version })].concat(
        F.whatsNew.map(function (w) { return el("div", { class: "wn", text: w }); })))
    ]);
  }
  function statusbar() {
    var bar = el("div", { class: "progress", role: "progressbar", "aria-valuemin": "0", "aria-valuemax": "100", "aria-valuenow": String(pct()) }, [
      el("div", { class: "progress-fill phase-" + (state.phase || "none") })
    ]);
    bar.firstChild.style.width = (state.play === "Ready" || state.play === "GameRunning" ? 100 : pct()) + "%";
    return el("footer", { class: "status" }, [
      el("div", { class: "status-text mono", text: "v" + F.release.version + " · " + F.release.channel + " · verified " + F.release.verifiedAgo }),
      el("div", { class: "status-live", text: statusText() }),
      bar,
      DIR === "A" ? playButton("ingot") : null
    ]);
  }
  function render() {
    var app = document.getElementById("app");
    var page;
    if (state.page === "home") page = DIR === "B" ? homeB() : DIR === "C" ? homeC() : homeA();
    else if (state.page === "news") page = newsPage();
    else if (state.page === "addons") page = addonsPage();
    else if (state.page === "settings") page = settingsPage();
    else page = accountPage();
    var focused = document.activeElement && document.activeElement.textContent;
    app.innerHTML = "";
    app.appendChild(el("div", { class: "frame" + (reduced ? " reduced" : "") }, [
      titlebar(),
      el("div", { class: "body" }, [rail(), el("main", { class: "page", id: "page" }, [page]), side()]),
      statusbar()
    ]));
    // keep keyboard focus on the same control across re-renders
    if (focused) {
      var btns = app.querySelectorAll("button");
      for (var i = 0; i < btns.length; i++) if (btns[i].textContent === focused) { btns[i].focus(); break; }
    }
  }
  // #progress=60 opens the mock paused mid-update (for screenshots and reviews)
  var m = /progress=([0-9]+)/.exec(location.hash || "");
  if (m) {
    state.progress = Math.min(100, +m[1]) / 100;
    state.phase = phaseAt(state.progress).id;
    state.play = state.progress >= 1 ? "Ready" : "Paused";
  }
  render();
})();
