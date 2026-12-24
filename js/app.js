/* HCS-CPS 离线搜索前端交互
 * 无第三方依赖，兼容 file:// 直接打开和任意静态 Web 服务器。
 */
(function () {
  "use strict";

  var doc = document;
  var THEME_KEY = "hcs-cps-theme";
  var EMPTY_ICON =
    '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">' +
    '<circle cx="10.8" cy="10.8" r="6.6" fill="none" stroke="currentColor" stroke-width="1.7"/>' +
    '<path d="m16 16 4.6 4.6" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>' +
    "</svg>";

  function byId(id) {
    return doc.getElementById(id);
  }

  function escapeHtml(value) {
    if (window.HCSCPS && window.HCSCPS.escapeHtml) return window.HCSCPS.escapeHtml(value);
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  // ── Theme ────────────────────────────────────────────────────────────
  function currentTheme() {
    return doc.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
  }

  function updateThemeButtons(theme) {
    var label = theme === "dark" ? "切换到浅色模式" : "切换到深色模式";
    doc.querySelectorAll(".theme-toggle").forEach(function (button) {
      button.setAttribute("aria-label", label);
      button.setAttribute("title", label);
    });
  }

  function applyTheme(theme, persist) {
    theme = theme === "dark" ? "dark" : "light";
    doc.documentElement.setAttribute("data-theme", theme);
    if (persist) {
      try {
        localStorage.setItem(THEME_KEY, theme);
      } catch (error) {
        /* file:// 或隐私模式下 localStorage 可能不可写，忽略即可 */
      }
    }
    updateThemeButtons(theme);
  }

  function initTheme() {
    updateThemeButtons(currentTheme());
    doc.querySelectorAll(".theme-toggle").forEach(function (button) {
      button.addEventListener("click", function () {
        applyTheme(currentTheme() === "dark" ? "light" : "dark", true);
      });
    });
    if (window.matchMedia) {
      var mq = window.matchMedia("(prefers-color-scheme: dark)");
      var onChange = function (event) {
        var saved = null;
        try {
          saved = localStorage.getItem(THEME_KEY);
        } catch (error) {
          saved = null;
        }
        if (saved !== "light" && saved !== "dark") applyTheme(event.matches ? "dark" : "light", false);
      };
      if (mq.addEventListener) mq.addEventListener("change", onChange);
      else if (mq.addListener) mq.addListener(onChange);
    }
  }

  // ── Copy buttons ─────────────────────────────────────────────────────
  function fallbackCopy(text) {
    var area = doc.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.top = "-1000px";
    area.style.left = "-1000px";
    area.style.opacity = "0";
    doc.body.appendChild(area);
    area.focus();
    area.select();
    area.setSelectionRange(0, text.length);
    var copied = false;
    try {
      copied = doc.execCommand("copy");
    } catch (error) {
      copied = false;
    }
    doc.body.removeChild(area);
    return copied;
  }

  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      try {
        return navigator.clipboard.writeText(text).then(
          function () { return true; },
          function () { return fallbackCopy(text); }
        );
      } catch (error) {
        /* fall through to execCommand */
      }
    }
    return Promise.resolve(fallbackCopy(text));
  }

  function initCopyButtons() {
    doc.querySelectorAll(".copy-code").forEach(function (button) {
      var timer = null;
      button.addEventListener("click", function () {
        var block = button.closest(".codehilite");
        var pre = block ? block.querySelector("pre") : null;
        if (!pre) return;
        var text = (pre.innerText !== undefined ? pre.innerText : pre.textContent)
          .replace(/\r\n/g, "\n")
          .replace(/\n$/, "");
        copyText(text).then(function (ok) {
          if (timer) window.clearTimeout(timer);
          button.classList.remove("is-copied", "is-failed");
          button.classList.add(ok ? "is-copied" : "is-failed");
          button.textContent = ok ? "已复制" : "复制失败";
          timer = window.setTimeout(function () {
            button.classList.remove("is-copied", "is-failed");
            button.textContent = "复制";
          }, 1800);
        });
      });
    });
  }

  // ── Keyboard shortcuts ───────────────────────────────────────────────
  function isTypingTarget(target) {
    if (!target) return false;
    var tag = (target.tagName || "").toLowerCase();
    return tag === "input" || tag === "textarea" || tag === "select" || target.isContentEditable === true;
  }

  function bindShortcuts(input) {
    doc.addEventListener("keydown", function (event) {
      var key = event.key || "";
      if ((event.ctrlKey || event.metaKey) && !event.altKey && key.toLowerCase() === "k") {
        event.preventDefault();
        input.focus();
        input.select();
        return;
      }
      if (key === "/" && !event.ctrlKey && !event.metaKey && !event.altKey && !isTypingTarget(event.target)) {
        event.preventDefault();
        input.focus();
      }
    });
  }

  function badgeHtml(item) {
    return (
      '<span class="badge risk-' + escapeHtml(item.risk) + '">' +
      escapeHtml(item.riskLabel || (window.HCS_SEARCH.meta.riskLabels || {})[item.risk] || item.risk) +
      "</span>"
    );
  }

  function quickChipsHtml() {
    return (
      '<div class="quick-searches" aria-label="试试这些搜索">' +
      '<span class="quick-label">试试</span>' +
      '<button class="quick-chip" type="button" data-query="template-list">template-list</button>' +
      '<button class="quick-chip" type="button" data-query="--host">--host</button>' +
      '<button class="quick-chip" type="button" data-query="hostcfg">hostcfg</button>' +
      '<button class="quick-chip" type="button" data-query="commit">commit</button>' +
      '<button class="quick-chip" type="button" data-query="避坑清单">避坑清单</button>' +
      "</div>"
    );
  }

  // ── Instant dropdown (home + every content page header) ──────────────
  function initDropdown(input, form, result, root) {
    var engine = window.HCSCPS;
    var data = window.HCS_SEARCH;
    var links = [];
    var active = -1;

    function listUrl(query) {
      return root + "list.html" + (query ? "#!kw=" + encodeURIComponent(query) : "");
    }

    function clearActive() {
      active = -1;
      input.removeAttribute("aria-activedescendant");
      links.forEach(function (link) {
        link.classList.remove("is-active");
        link.setAttribute("aria-selected", "false");
      });
    }

    function hide() {
      result.hidden = true;
      input.setAttribute("aria-expanded", "false");
      clearActive();
    }

    function setActive(index) {
      if (!links.length) return;
      if (index >= links.length) index = 0;
      if (index < 0) index = links.length - 1;
      links.forEach(function (link, i) {
        var selected = i === index;
        link.classList.toggle("is-active", selected);
        link.setAttribute("aria-selected", selected ? "true" : "false");
      });
      active = index;
      input.setAttribute("aria-activedescendant", links[active].id);
      if (links[active].scrollIntoView) links[active].scrollIntoView({ block: "nearest" });
    }

    function commandResultHtml(item) {
      return (
        '<a class="result-item" role="option" aria-selected="false" href="' +
        escapeHtml(root + item.path) + '">' +
        '<span class="result-dot risk-' + escapeHtml(item.risk) + '" aria-hidden="true"></span>' +
        '<span class="result-copy">' +
        '<span class="result-title"><strong>' + engine.highlightHtml(item.name, input.value) +
        "</strong>" + badgeHtml(item) + "</span>" +
        '<span class="result-desc">' + engine.highlightHtml(item.summary, input.value) + "</span>" +
        "</span>" +
        '<span class="result-enter" aria-hidden="true">↵</span>' +
        "</a>"
      );
    }

    function sectionResultHtml(item) {
      return (
        '<a class="result-item result-section" role="option" aria-selected="false" href="' +
        escapeHtml(root + item.path) + '">' +
        '<span class="result-kind">手册</span>' +
        '<span class="result-copy">' +
        '<span class="result-title"><strong>' + engine.highlightHtml(item.title, input.value) + "</strong></span>" +
        '<span class="result-desc">' + engine.highlightHtml(engine.makeSnippet(item.text, input.value, 55), input.value) + "</span>" +
        "</span>" +
        '<span class="result-enter" aria-hidden="true">↵</span>' +
        "</a>"
      );
    }

    function render(query) {
      var trimmed = query.trim();
      if (!trimmed) {
        hide();
        result.innerHTML = "";
        links = [];
        return;
      }
      var response = engine.search(data, trimmed, { limitCommands: 6, limitSections: 3 });
      var html = "";
      var i;

      if (response.totalCommands > 0) {
        for (i = 0; i < response.commands.length; i += 1) {
          html += commandResultHtml(response.commands[i]);
        }
      } else if (response.totalSections > 0) {
        for (i = 0; i < response.sections.length; i += 1) {
          html += sectionResultHtml(response.sections[i]);
        }
      } else {
        html =
          '<div class="result-empty" role="status"><strong>没有找到匹配项</strong>' +
          "<span>试试 <code>template-list</code>、<code>--host</code>、<code>hostcfg</code> 或“避坑”。</span></div>";
      }

      if (response.totalCommands > 0 || response.totalSections > 0) {
        html +=
          '<a class="result-all" role="option" aria-selected="false" href="' +
          escapeHtml(listUrl(trimmed)) + '">' +
          "<span>查看全部搜索结果</span>" +
          '<span class="result-count">' + response.totalCommands + " 条命令 · " +
          response.totalSections + " 篇相关章节</span>" +
          '<span class="result-enter" aria-hidden="true">↵</span>' +
          "</a>";
      }

      result.innerHTML = html;
      links = Array.prototype.slice.call(result.querySelectorAll(".result-item, .result-all"));
      links.forEach(function (link, index) {
        link.id = "result-option-" + index;
      });
      active = -1;
      input.removeAttribute("aria-activedescendant");
      result.hidden = false;
      input.setAttribute("aria-expanded", "true");
    }

    input.addEventListener("input", function () {
      render(input.value);
    });
    input.addEventListener("focus", function () {
      if (input.value.trim()) render(input.value);
    });
    input.addEventListener("blur", function () {
      window.setTimeout(function () {
        if (!result.contains(doc.activeElement)) hide();
      }, 160);
    });
    input.addEventListener("keydown", function (event) {
      var key = event.key;
      if (key === "ArrowDown") {
        event.preventDefault();
        if (result.hidden) render(input.value);
        setActive(active + 1);
      } else if (key === "ArrowUp") {
        event.preventDefault();
        if (result.hidden) render(input.value);
        setActive(active - 1);
      } else if (key === "Escape") {
        if (!result.hidden) {
          event.preventDefault();
          hide();
        }
      } else if (key === "Enter" && active >= 0 && links[active]) {
        event.preventDefault();
        window.location.href = links[active].href;
      } else if (key === "Tab") {
        hide();
      }
    });

    result.addEventListener("mousemove", function (event) {
      var link = event.target.closest ? event.target.closest(".result-item, .result-all") : null;
      if (!link) return;
      var index = links.indexOf(link);
      if (index !== -1 && index !== active) setActive(index);
    });

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      var query = input.value.trim();
      if (!query) {
        input.focus();
        return;
      }
      window.location.href = listUrl(query);
    });

    // Quick-search chips start a real query in the field and open suggestions.
    doc.addEventListener("click", function (event) {
      var chip = event.target.closest ? event.target.closest(".quick-chip[data-query]") : null;
      if (!chip) return;
      input.value = chip.getAttribute("data-query") || "";
      input.focus();
      input.dispatchEvent(new Event("input", { bubbles: true }));
    });
  }

  // ── Full results page ────────────────────────────────────────────────
  function readHashQuery() {
    var hash = window.location.hash || "";
    var marker = "!kw=";
    var at = hash.indexOf(marker);
    if (at === -1) return "";
    var raw = hash.slice(at + marker.length).split("&")[0];
    try {
      return decodeURIComponent(raw.replace(/\+/g, " "));
    } catch (error) {
      return raw;
    }
  }

  function writeHashQuery(query) {
    var hash = query ? "#!kw=" + encodeURIComponent(query) : "";
    try {
      window.history.replaceState(null, "", window.location.pathname + window.location.search + hash);
    } catch (error) {
      if (query) window.location.hash = "!kw=" + encodeURIComponent(query);
      else if (window.history && window.history.replaceState) {
        try { window.history.replaceState(null, "", window.location.pathname); } catch (ignored) {}
      }
    }
  }

  function initListPage(input, form, root) {
    var engine = window.HCSCPS;
    var data = window.HCS_SEARCH;
    var listRoot = byId("search_list_result");
    var summary = byId("results_summary");

    function emptyStateHtml(query) {
      var hasQuery = Boolean(query && query.trim());
      var title = hasQuery ? "没有找到匹配项" : "从一个关键词开始";
      var message = hasQuery
        ? "没有命令或章节同时包含这些关键词。换个说法、少输一个词，或试试下面这些："
        : "可以搜命令名、参数、中文说明，甚至手册里的回显字段。输入 template-list、--host，或者直接问“怎么查主机”。";
      return (
        '<div class="empty-state">' +
        '<div class="empty-icon" aria-hidden="true">' + EMPTY_ICON + "</div>" +
        "<h2>" + title + "</h2>" +
        "<p>" + escapeHtml(message) + "</p>" +
        quickChipsHtml() +
        "</div>"
      );
    }

    function commandHitHtml(item, query) {
      var snippet = item.descriptionPlain
        ? '<p class="hit-snippet">' + engine.highlightHtml(engine.makeSnippet(item.descriptionPlain, query, 76), query) + "</p>"
        : "";
      var commit = item.commit && item.name !== "cps commit"
        ? '<span class="meta-pill commit-pill">需 <code>cps commit</code></span>'
        : "";
      return (
        '<li class="search-hit command-hit">' +
        '<div class="hit-head"><span class="hit-type">命令</span>' +
        badgeHtml(item) +
        '<span class="hit-context">' + escapeHtml(item.groupLabel || "") + "</span>" +
        commit +
        "</div>" +
        '<a class="hit-title" href="' + escapeHtml(root + item.path) + '"><strong>' +
        engine.highlightHtml(item.name, query) +
        '</strong><span class="hit-arrow" aria-hidden="true">→</span></a>' +
        '<p class="hit-desc">' + engine.highlightHtml(item.summary, query) + "</p>" +
        snippet +
        "</li>"
      );
    }

    function sectionHitHtml(item, query) {
      var snippet = engine.makeSnippet(item.text || item.title, query, 78);
      return (
        '<li class="search-hit section-hit">' +
        '<div class="hit-head"><span class="hit-type">手册内容</span>' +
        '<span class="hit-context">' + escapeHtml(item.chapterTitle || "") + "</span></div>" +
        '<a class="hit-title" href="' + escapeHtml(root + item.path) + '"><strong>' +
        engine.highlightHtml(item.title, query) +
        '</strong><span class="hit-arrow" aria-hidden="true">→</span></a>' +
        '<p class="hit-desc">' + engine.highlightHtml(snippet, query) + "</p>" +
        "</li>"
      );
    }

    function renderList(query, updateHash) {
      query = query == null ? "" : String(query);
      if (updateHash) writeHashQuery(query.trim());
      var trimmed = query.trim();
      if (!trimmed) {
        summary.textContent = "输入关键词，搜索 " + data.meta.commandCount + " 条命令与 " +
          data.meta.chapterCount + " 个手册章节。";
        listRoot.innerHTML = emptyStateHtml("");
        return;
      }

      var response = engine.search(data, trimmed, { limitSections: 14 });
      summary.textContent =
        "“" + (trimmed.length > 72 ? trimmed.slice(0, 72) + "…" : trimmed) + "”的搜索结果：找到 " +
        response.totalCommands + " 条命令、" + response.totalSections + " 篇相关章节。";

      if (response.totalCommands === 0 && response.totalSections === 0) {
        listRoot.innerHTML = emptyStateHtml(trimmed);
        return;
      }

      var html = "";
      if (response.totalCommands > 0) {
        var commandItems = response.commands.map(function (item) {
          return commandHitHtml(item, trimmed);
        }).join("");
        html +=
          '<section class="result-block" aria-labelledby="results-commands">' +
          '<div class="result-block-head"><h2 id="results-commands">命令</h2>' +
          "<span>" + response.totalCommands + " 条</span></div>" +
          '<ul class="search-result-list" id="search_list">' + commandItems + "</ul>" +
          "</section>";
      }

      if (response.totalSections > 0) {
        var sectionItems = response.sections.map(function (item) {
          return sectionHitHtml(item, trimmed);
        }).join("");
        var hiddenCount = response.totalSections - response.sections.length;
        html +=
          '<section class="result-block" aria-labelledby="results-sections">' +
          '<div class="result-block-head"><h2 id="results-sections">手册内容</h2>' +
          "<span>" + response.totalSections + " 篇相关章节</span></div>" +
          '<ul class="search-result-list">' + sectionItems + "</ul>" +
          (hiddenCount > 0
            ? '<p class="results-note">还有 ' + hiddenCount + " 篇相关章节未显示。试试更具体的关键词，缩小范围。</p>"
            : "") +
          "</section>";
      }
      listRoot.innerHTML = html;
    }

    input.addEventListener("input", function () {
      renderList(input.value, true);
    });
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      renderList(input.value, true);
    });

    window.addEventListener("hashchange", function () {
      var query = readHashQuery();
      if (query !== input.value) input.value = query;
      renderList(query, false);
    });

    doc.addEventListener("click", function (event) {
      var chip = event.target.closest ? event.target.closest(".quick-chip[data-query]") : null;
      if (!chip) return;
      input.value = chip.getAttribute("data-query") || "";
      input.focus();
      input.dispatchEvent(new Event("input", { bubbles: true }));
    });

    var initial = readHashQuery();
    if (initial) input.value = initial;
    renderList(initial, false);
  }

  function start() {
    initTheme();
    initCopyButtons();

    var input = byId("query");
    var form = byId("site-search");
    var result = byId("result");
    if (!input || !form || !result || !window.HCSCPS || !window.HCS_SEARCH) return;

    bindShortcuts(input);
    var root = doc.body.getAttribute("data-root") || "";
    if (byId("search_list_result")) initListPage(input, form, root);
    else initDropdown(input, form, result, root);
  }

  if (doc.readyState === "loading") doc.addEventListener("DOMContentLoaded", start);
  else start();
})();
