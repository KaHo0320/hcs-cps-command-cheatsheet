/* HCS-CPS 离线搜索内核
 * 纯函数、无依赖，浏览器和 Node 测试共用。
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory();
  } else {
    root.HCSCPS = factory();
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  // 把常见中文问法归一到手册里出现的词，降低“查/查看/查询”等差异带来的漏检。
  var SYNONYMS = [
    ["查看", "查"],
    ["查询", "查"],
    ["修改", "改"],
    ["更新", "改"],
    ["删除", "删"],
    ["移除", "删"],
    ["新增", "加"],
    ["添加", "加"],
    ["创建", "加"],
  ];

  var STOP_WORDS = {
    "的": true, "了": true, "吗": true, "呢": true, "一下": true,
    "请问": true, "怎么": true, "如何": true, "怎样": true,
    "命令": true, "用法": true, "使用": true, "cps": true,
  };

  // 手册里同一概念常中英文混写。把中文术语规整为独立的英文词，既能让
  // “启动模板”命中 host-template-instance-operate，也能让“查主机”召回
  // host-list / host-show，而不必要求用户背完整命令名。
  var BILINGUAL = [
    ["软件包", " package "], ["主机", " host "], ["模板", " template "],
    ["实例", " instance "], ["配置", " config "], ["服务", " service "],
    ["角色", " role "], ["集群", " cluster "], ["网络", " network "],
    ["版本", " version "], ["提交", " commit "],
  ];

  function canonicalize(value) {
    var s = String(value == null ? "" : value).normalize("NFKC").toLowerCase();
    for (var i = 0; i < SYNONYMS.length; i++) {
      s = s.split(SYNONYMS[i][0]).join(SYNONYMS[i][1]);
    }
    for (var j = 0; j < BILINGUAL.length; j++) {
      s = s.split(BILINGUAL[j][0]).join(BILINGUAL[j][1]);
    }
    s = s.replace(/[_\u2010-\u2015]/g, "-");
    return s.replace(/\s+/g, " ").trim();
  }

  function cleanRawToken(token) {
    return token.replace(/^[\s,，。；;：:、？！?!()（）\[\]【】"“”'‘’《》]+/, "")
      .replace(/[\s,，。；;：:、？！?!()（）\[\]【】"“”'‘’《》]+$/, "");
  }

  function cleanIntent(token) {
    // 中文查询经常不带空格，例如“怎么查主机”“修改配置的命令”。
    return token
      .replace(/^(请问|怎么|如何|怎样|想要|想|能否|可以|请|要)/, "")
      .replace(/(怎么用|命令|用法|吗|呢)$/, "");
  }

  function rawTokens(query) {
    return String(query == null ? "" : query).trim().split(/\s+/)
      .map(cleanRawToken).filter(Boolean);
  }

  function tokenize(query) {
    var raw = canonicalize(query);
    if (!raw) return [];
    var original = raw.split(" ").map(cleanRawToken).filter(Boolean);
    var tokens = [];
    original.forEach(function (token) {
      var cleaned = cleanRawToken(cleanIntent(cleanIntent(token)));
      if (/^[a-z][a-z0-9-]*s$/.test(cleaned) && !/(ss|us|is)$/.test(cleaned)) {
        // 轻量英文复数归一：list templates / list hosts / show roles。
        cleaned = cleaned.slice(0, -1);
      }
      if (cleaned && !STOP_WORDS[cleaned] && tokens.indexOf(cleaned) === -1) {
        tokens.push(cleaned);
      }
    });
    // 单独搜 cps / 命令 时不要变成空查询：仍返回全部相关结果。
    if (!tokens.length) {
      original.forEach(function (token) {
        if (token && tokens.indexOf(token) === -1) tokens.push(token);
      });
    }
    return tokens;
  }

  function highlightTerms(query) {
    if (Array.isArray(query)) {
      return query.filter(Boolean);
    }
    var raw = rawTokens(query);
    var terms = [];
    function add(term) {
      if (!term) return;
      var key = term.toLowerCase();
      if (STOP_WORDS[key]) return;
      if (!terms.some(function (existing) { return existing.toLowerCase() === key; })) terms.push(term);
    }
    raw.forEach(add);
    tokenize(query).forEach(function (token) {
      // 单字（如意图词“查”）不单独高亮，避免整页漂满荧光笔。
      if (token.length >= 2) add(token);
    });
    // 英文规整词在原始中文正文中不可见，额外高亮原始中文术语。
    BILINGUAL.forEach(function (pair) {
      if (String(query).indexOf(pair[0]) !== -1) add(pair[0]);
    });
    var fallback = raw;
    if (!terms.length) terms = fallback;
    return terms.filter(function (token, i) {
      return terms.findIndex(function (other) {
        return other.toLowerCase() === token.toLowerCase();
      }) === i;
    }).sort(function (a, b) { return b.length - a.length; });
  }

  function escapeHtml(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch];
    });
  }

  function escapeRegExp(value) {
    return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  }

  function highlightHtml(text, query) {
    var value = String(text == null ? "" : text);
    var terms = highlightTerms(query).filter(Boolean);
    if (!terms.length) return escapeHtml(value);
    var re = new RegExp("(" + terms.map(escapeRegExp).join("|") + ")", "gi");
    return value.split(re).map(function (part, index) {
      return index % 2 === 1 ? '<mark class="kw">' + escapeHtml(part) + "</mark>" : escapeHtml(part);
    }).join("");
  }

  function findEarliest(text, terms) {
    var lower = text.toLowerCase();
    var best = -1;
    var bestLength = 0;
    for (var i = 0; i < terms.length; i++) {
      var pos = lower.indexOf(terms[i].toLowerCase());
      if (pos !== -1 && (best === -1 || pos < best)) {
        best = pos;
        bestLength = terms[i].length;
      }
    }
    return { index: best, length: bestLength };
  }

  function makeSnippet(text, query, radius) {
    var plain = String(text == null ? "" : text).replace(/\s+/g, " ").trim();
    radius = radius || 52;
    if (plain.length <= radius * 2 + 30) return plain;
    var found = findEarliest(plain, highlightTerms(query));
    var at = found.index < 0 ? 0 : found.index;
    var start = Math.max(0, at - radius);
    var end = Math.min(plain.length, at + Math.max(found.length, 1) + radius);
    if (start > 0) {
      var nextSpace = plain.indexOf(" ", start + 8);
      if (nextSpace !== -1 && nextSpace < at) start = nextSpace + 1;
    }
    if (end < plain.length) {
      var prevSpace = plain.lastIndexOf(" ", end - 8);
      if (prevSpace !== -1 && prevSpace > at) end = prevSpace;
    }
    return (start > 0 ? "…" : "") + plain.slice(start, end).trim() + (end < plain.length ? "…" : "");
  }

  function countOccurrences(haystack, needle, cap) {
    if (!needle) return 0;
    var count = 0;
    var at = 0;
    while (count < cap) {
      var pos = haystack.indexOf(needle, at);
      if (pos === -1) break;
      count++;
      at = pos + needle.length;
    }
    return count;
  }

  function commandScore(cmd, tokens, fullQuery) {
    var name = canonicalize(cmd.name || "");
    var alias = canonicalize(cmd.alias || cmd.name || "");
    var hay = canonicalize(cmd.searchText || "");
    for (var i = 0; i < tokens.length; i++) {
      if (hay.indexOf(tokens[i]) === -1) return -1;
    }

    var score = 0;
    if (name === fullQuery || alias === fullQuery) {
      score += 2400;
    } else if (name.indexOf(fullQuery) === 0 || alias.indexOf(fullQuery) === 0) {
      score += 1050;
    } else if (name.indexOf(fullQuery) !== -1 || alias.indexOf(fullQuery) !== -1) {
      score += 700;
    }

    var keywordText = canonicalize(cmd.keywords || "");
    var summary = canonicalize(cmd.summary || "");
    var desc = canonicalize((cmd.descriptionPlain || cmd.description || "") + " " + (cmd.usage || ""));
    var listingIntent = /(^|[^a-z])(list|ls)([^a-z]|$)|列出|列举|列表|显示|查看|查|所有|全部/.test(fullQuery);
    // 只输入一个英文前缀（如 hostcfg / template / host）时，同档优先只读命令，
    // 避免把“查一下族命令”的用户直接引向新增/删除等写操作。
    if (cmd.risk === "read" && tokens.length === 1 && /^[a-z][a-z0-9-]*$/.test(fullQuery)) score += 60;
    if (listingIntent && /-list$/.test(alias)) {
      score += 20;
      // “查主机”优先 host-list，而不是仅因名字里带 list 的 host-role-list。
      if (tokens.indexOf(alias.slice(0, -5)) !== -1) score += 70;
    }
    tokens.forEach(function (token) {
      var aliasAt = alias.indexOf(token);
      if (aliasAt !== -1) {
        score += 240 - Math.min(aliasAt, 50) * 2;
      }
      if (keywordText.indexOf(token) !== -1) score += 95;
      if (summary.indexOf(token) !== -1) score += 45;
      if (desc.indexOf(token) !== -1) score += 18;
    });

    // 同一档内短命令名更可能是用户想找的子命令。
    score += Math.max(0, 60 - name.length) * 0.4;
    return score;
  }

  function sectionScore(section, tokens, fullQuery) {
    var title = canonicalize(section.title || "");
    var hay = canonicalize((section.title || "") + " " + (section.text || ""));
    for (var i = 0; i < tokens.length; i++) {
      if (hay.indexOf(tokens[i]) === -1) return -1;
    }
    var score = 0;
    if (title.indexOf(fullQuery) !== -1) score += 460;
    tokens.forEach(function (token) {
      if (title.indexOf(token) !== -1) score += 120;
      score += Math.min(5, countOccurrences(hay, token, 5)) * 16;
    });
    // 章节越具体越优先，避免父章节把子章节挤到后面。
    score -= (section.level || 1) * 8;
    return score;
  }

  function search(index, query, options) {
    index = index || {};
    options = options || {};
    var rawQuery = String(query == null ? "" : query).trim();
    var fullQuery = canonicalize(rawQuery);
    var tokens = tokenize(rawQuery);
    var empty = { query: rawQuery, commands: [], sections: [], totalCommands: 0, totalSections: 0 };
    if (!rawQuery || !tokens.length) return empty;

    var commands = [];
    (index.commands || []).forEach(function (cmd, order) {
      var score = commandScore(cmd, tokens, fullQuery);
      if (score >= 0) commands.push({ item: cmd, score: score, order: order });
    });
    commands.sort(function (a, b) { return b.score - a.score || a.order - b.order; });

    var sections = [];
    (index.sections || []).forEach(function (section, order) {
      var score = sectionScore(section, tokens, fullQuery);
      if (score >= 0) sections.push({ item: section, score: score, order: order });
    });
    sections.sort(function (a, b) { return b.score - a.score || a.order - b.order; });

    var totalCommands = commands.length;
    var totalSections = sections.length;
    if (options.limitCommands) commands = commands.slice(0, options.limitCommands);
    if (options.limitSections) sections = sections.slice(0, options.limitSections);
    return {
      query: rawQuery,
      commands: commands.map(function (entry) { return entry.item; }),
      sections: sections.map(function (entry) { return entry.item; }),
      totalCommands: totalCommands,
      totalSections: totalSections,
    };
  }

  return {
    canonicalize: canonicalize,
    tokenize: tokenize,
    highlightTerms: highlightTerms,
    highlightHtml: highlightHtml,
    escapeHtml: escapeHtml,
    makeSnippet: makeSnippet,
    search: search,
  };
});
