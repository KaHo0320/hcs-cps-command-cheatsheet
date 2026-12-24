#!/usr/bin/env python3
"""Build the HCS-CPS offline command search site from the source manual.

Usage:
    python build.py

Runtime dependencies (only needed when regenerating; the generated site has no
dependencies): markdown and Pygments.  requirements.txt lists the versions.
"""

from __future__ import annotations

import html
import json
import os
import re
import sys
from collections import OrderedDict
from pathlib import Path

BASE = Path(__file__).resolve().parent
for deps in (os.environ.get("HCS_BUILD_DEPS"), BASE.parent / "_build_deps"):
    if deps and Path(deps).is_dir():
        sys.path.insert(0, str(Path(deps)))

try:
    import markdown
    from lxml import etree, html as lh
    from pygments.formatters import HtmlFormatter
except ImportError as exc:  # pragma: no cover - helpful message for rebuilds
    raise SystemExit(
        "缺少重建依赖。请先执行 `pip install -r requirements.txt` 后重试。\n" + str(exc)
    )

from metadata import COMMAND_META, GROUPS, RISK_LABELS

MANUAL = BASE / "HCS-CPS命令速查手册.md"
DATA_DATE = "2026-12-17"

CHAPTER_SUMMARIES = {
    1: "登录控制节点、导入环境变量，先记住三条铁律与占位符约定。",
    2: "先分清 service / template / instance / role / host / hostcfg，再看命令。",
    3: "查询服务、组件模板、实例与标准/扩展配置，以及对应的写操作。",
    4: "角色与主机的对应关系、hostid 与 MAC 映射、组件实例启停/倒换。",
    5: "网络组、存储规则、站点仲裁、内核参数与资源隔离组的规则及 item。",
    6: "network / cluster / pod 查询、POD helper，以及 cps commit 的边界。",
    7: "升级、驱动适配才会用到的版本与服务包命令（注意老版本差异）。",
    8: "场景 A–D：把多条命令按官方流程串起来，不在现场临时拼命令。",
    9: "回显字段怎么读：从 service 到 network 的常见列与含义。",
    10: "十四条避坑：写操作、回显格式、字符差异、集群参数与残留状态。",
    11: "华为官方文档入口、社区参考说明与按字母序排列的命令索引。",
}

GROUP_ORDER = [key for key, _ in GROUPS]
GROUP_LABELS = dict(GROUPS)
GROUPS_WITHOUT_COMMIT = {"commit"}

# One command is explained in prose + a code block instead of a syntax table in
# the source manual.  Keep that information curated rather than dropping the
# command from the index.
COMMAND_FALLBACK = {
    "cps host-template-instance-operate": {
        "usages": [
            "cps host-template-instance-operate --service <SERVICE_NAME> <TEMPLATE_NAME> \\\n  --action <ACTION> [--host <HOST_ID>]"
        ],
        "descriptions": [
            "启停、倒换或实时查询组件实例。手册 §4.4 写明：注意不是 `template-instance-operate`。",
            "**`--action` 可取值：** `start` 启动指定组件实例；`stop` 停止指定组件实例（高风险，影响业务/部署）；`swap` 主备倒换（仅适用于官方明确支持主备倒换的组件，如某些 gaussdb 场景）；`runtimequery` 查询实例实时运行状态（只读性质）。",
            "**关于 `--host`（极易踩坑）：** 带 `--host <HOST_ID>` 时只操作/查询部署在该主机上的那个组件实例；不带 `--host` 时默认作用于部署了该组件的所有主机，即批量操作。永远先查实例，再显式带目标 `HOST_ID`。",
            "**不要假设有 `restart` 动作。** 公开文档中重启组件通常用先 `--action stop`、再 `--action start` 两步实现（部分组件还要等状态变为故障/就绪再启动）；先后顺序、等待时间按对应组件维护指南执行。",
        ],
        "notes": [
            "巡检/恢复前先查 `template-instance-list`，只看故障实例，不要无脑全量 stop；停止后状态可能显示 `fault`，这可能是等待再启动的中间状态，不等于立即失败。",
        ],
    }
}


# ──────────────────────────────────────────────────────────────────────────────
# Small text helpers
# ──────────────────────────────────────────────────────────────────────────────


def esc(value) -> str:
    return html.escape(str(value), quote=True)


def strip_md_inline(text: str) -> str:
    value = re.sub(r"`([^`]*)`", r"\1", text)
    value = re.sub(r"\*\*([^*]+)\*\*", r"\1", value)
    value = re.sub(r"__([^_]+)__", r"\1", value)
    value = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", value)
    return re.sub(r"\s+", " ", value).strip()


def strip_tags(fragment: str) -> str:
    root = lh.fragment_fromstring(fragment, create_parent="div")
    return re.sub(r"\s+", " ", root.text_content()).strip()


def text_with_spacing(element) -> str:
    """Extract readable text while keeping block boundaries as spaces."""
    block_tags = {
        "p", "div", "li", "tr", "td", "th", "pre", "blockquote",
        "h1", "h2", "h3", "h4", "h5", "h6", "table", "ul", "ol", "hr", "br",
    }
    parts: list[str] = []

    def walk(node):
        if node.text:
            parts.append(node.text)
        for child in node:
            if isinstance(child.tag, str) and child.tag in block_tags:
                parts.append(" ")
            walk(child)
            if child.tail:
                parts.append(child.tail)
            if isinstance(child.tag, str) and child.tag in block_tags:
                parts.append(" ")

    walk(element)
    return re.sub(r"\s+", " ", " ".join(parts)).strip()


# ──────────────────────────────────────────────────────────────────────────────
# Markdown rendering, shared by manual pages and command pages
# ──────────────────────────────────────────────────────────────────────────────


def render_markdown(source: str) -> str:
    if not source.strip():
        return ""
    md = markdown.Markdown(
        extensions=["tables", "fenced_code", "codehilite", "attr_list", "sane_lists"],
        extension_configs={
            "codehilite": {
                "guess_lang": False,
                "noclasses": False,
                "css_class": "codehilite",
                "pygments_style": "friendly",
            }
        },
    )
    rendered = md.convert(source)
    root = lh.fragment_fromstring(rendered, create_parent="div")

    # Copy button for every highlighted code block.
    for block in root.xpath(
        './/div[contains(concat(" ", normalize-space(@class), " "), " codehilite ")]'
    ):
        if block.xpath("./button[contains(@class, 'copy-code')]"):
            continue
        button = etree.SubElement(block, "button")
        button.set("type", "button")
        button.set("class", "copy-code")
        button.set("aria-label", "复制代码")
        button.set("title", "复制代码")
        button.text = "复制"

    # Let wide manual tables scroll instead of breaking the page on mobile.
    for table in list(root.xpath(".//table")):
        parent = table.getparent()
        if parent is not None and "table-wrap" in (parent.get("class") or ""):
            continue
        wrapper = etree.Element("div")
        wrapper.set("class", "table-wrap")
        wrapper.set("tabindex", "0")
        wrapper.set("role", "region")
        wrapper.set("aria-label", "手册表格，可横向滚动")
        table.addprevious(wrapper)
        wrapper.append(table)

    for anchor in root.xpath(".//a[starts-with(@href, 'http')]"):
        anchor.set("target", "_blank")
        anchor.set("rel", "noopener noreferrer")

    return "".join(
        etree.tostring(child, encoding="unicode", method="html") for child in root
    )


def render_inline(source: str) -> str:
    rendered = render_markdown(source).strip()
    match = re.fullmatch(r"<p>(.*)</p>", rendered, re.S)
    return match.group(1) if match else rendered


def code_block(source: str, language: str = "bash") -> str:
    fenced = "```" + language + "\n" + source.rstrip() + "\n```"
    return render_markdown(fenced)


# ──────────────────────────────────────────────────────────────────────────────
# Source manual: header, chapters, command tables and code examples
# ──────────────────────────────────────────────────────────────────────────────


def split_manual(text: str):
    lines = text.splitlines()
    title_line = next(line for line in lines if line.startswith("# "))
    source_title = title_line[2:].strip()
    toc_at = lines.index("## 目录")
    intro_lines = lines[1:toc_at]
    while intro_lines and intro_lines[-1].strip() in ("", "---"):
        intro_lines.pop()

    starts = [
        (index, int(match.group(1)), match.group(2).strip())
        for index, line in enumerate(lines)
        if (match := re.match(r"^## (\d+)\. (.+)$", line))
    ]
    chapters = []
    for pos, (start, number, rest) in enumerate(starts):
        end = starts[pos + 1][0] if pos + 1 < len(starts) else len(lines)
        chunk = lines[start:end]
        while chunk and chunk[-1].strip() in ("", "---"):
            chunk.pop()
        chapters.append({"number": number, "source_title": rest, "lines": chunk})
    return source_title, "\n".join(intro_lines).strip(), chapters


def slugify_heading(text: str) -> str:
    value = text.lower().strip()
    value = re.sub(r"[^\w\u3400-\u9fff-]+", "-", value)
    value = re.sub(r"-+", "-", value).strip("-")
    return value or "section"


def prepare_chapter(chapter: dict):
    """Assign explicit, readable heading IDs, promote the chapter heading, and
    strip the manual's global TOC front matter (it is rebuilt for the site)."""
    number = chapter["number"]
    filename = f"chapter-{number:02d}.html"
    out: list[str] = []
    headings: list[dict] = []
    used_ids: set[str] = set()
    in_fence = False
    special = {
        "常用回显过滤示例": "example-grep",
        "部署/去部署角色的典型写法": "role-deploy",
        "华为官方文档": "official-docs",
        "社区/技术博客交叉参考": "community-references",
        "附：本文命令索引": "command-index",
    }

    def unique_id(base: str) -> str:
        candidate = base
        suffix = 2
        while candidate in used_ids:
            candidate = f"{base}-{suffix}"
            suffix += 1
        used_ids.add(candidate)
        return candidate

    for line in chapter["lines"]:
        if line.startswith("```"):
            in_fence = not in_fence
            out.append(line)
            continue
        if not in_fence:
            match = re.match(r"^(#{2,4}) (.+)$", line)
            if match:
                orig_level = len(match.group(1))
                raw_title = match.group(2).strip()
                plain_title = strip_md_inline(raw_title)
                if orig_level == 2:
                    heading_id = f"chapter-{number:02d}"
                else:
                    numbered = re.match(r"^(\d+)\.(\d+)\b", plain_title)
                    scenario = re.match(r"^场景 ([A-D])", plain_title)
                    if numbered:
                        heading_id = f"sec-{numbered.group(1)}-{numbered.group(2)}"
                    elif scenario:
                        heading_id = f"scenario-{scenario.group(1).lower()}"
                    else:
                        heading_id = next(
                            (value for prefix, value in special.items() if plain_title.startswith(prefix)),
                            slugify_heading(plain_title),
                        )
                heading_id = unique_id(heading_id)
                new_level = max(1, orig_level - 1)
                headings.append(
                    {
                        "id": heading_id,
                        "level": new_level,
                        "orig_level": orig_level,
                        "title": plain_title,
                        "raw_title": raw_title,
                    }
                )
                out.append("#" * new_level + " " + raw_title + " {#" + heading_id + "}")
                continue
        out.append(line)

    return {
        "number": number,
        "number_str": f"{number:02d}",
        "source_title": chapter["source_title"],
        "summary": CHAPTER_SUMMARIES[number],
        "filename": filename,
        "page_path": f"manual/{filename}",
        "markdown": "\n".join(out) + "\n",
        "headings": headings,
    }


def command_name_from_cell(cell: str) -> str | None:
    codes = re.findall(r"`([^`]+)`", cell)
    if not codes:
        return None
    first = codes[0].strip()
    match = re.match(r"^(cps(?: [a-z][a-z0-9-]+|-[a-z][a-z0-9-]+))", first)
    return match.group(1) if match else None


def parse_index_rows(text: str):
    tail = text.split("### 附：本文命令索引", 1)[1]
    rows = []
    for line in tail.splitlines():
        if not line.startswith("| `"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 3:
            continue
        name = command_name_from_cell(cells[0])
        if not name:
            continue
        rows.append(
            {
                "name": name,
                "summary": cells[1],
                "sections": cells[2],
            }
        )
    return rows


def parse_detail_rows(text: str, names: set[str]):
    chapter9 = text.index("## 9. 回显字段怎么读")
    grouped: dict[str, list[dict]] = {name: [] for name in names}
    for lineno, line in enumerate(text[:chapter9].splitlines(), 1):
        if not line.startswith("| `"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if not cells:
            continue
        name = command_name_from_cell(cells[0])
        if name not in grouped:
            continue
        usage_text = cells[0].replace("`", "").strip()
        usages = [part.strip() for part in re.split(r"\s+或\s+", usage_text) if part.strip()]
        grouped[name].append(
            {
                "line": lineno,
                "usages": usages,
                "description": cells[1] if len(cells) > 1 else "",
                "note": cells[2] if len(cells) > 2 else "",
            }
        )
    return grouped


def extract_code_blocks(text: str):
    blocks = []
    lines = text.splitlines()
    in_block = False
    current: list[str] = []
    start_line = 0
    language = ""
    heading = ""
    for index, line in enumerate(lines):
        if line.startswith("```"):
            if not in_block:
                in_block = True
                current = []
                start_line = index + 1
                language = line[3:].strip() or "text"
            else:
                in_block = False
                blocks.append(
                    {
                        "id": len(blocks) + 1,
                        "start_line": start_line + 1,
                        "end_line": index + 1,
                        "language": language,
                        "heading": heading,
                        "code": "\n".join(current),
                    }
                )
            continue
        if in_block:
            current.append(line)
        else:
            match = re.match(r"^#{3,4} (.+)$", line)
            if match:
                heading = strip_md_inline(match.group(1))
    return blocks


def extract_flags(usages: list[str]) -> list[str]:
    found: list[str] = []
    pattern = re.compile(r"(?<![\w-])(--[a-z][a-z0-9-]*|-[a-z][a-z0-9-]*)(?=\s|$|[>,=])")
    for usage in usages:
        for match in pattern.finditer(usage):
            flag = match.group(1)
            if flag not in found:
                found.append(flag)
    return found


def plain_for_search(text: str) -> str:
    value = re.sub(r"`([^`]*)`", r"\1", text)
    value = re.sub(r"\*\*([^*]+)\*\*", r"\1", value)
    value = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", value)
    return re.sub(r"\s+", " ", value).strip()


# ──────────────────────────────────────────────────────────────────────────────
# Theme, shared chrome and page skeletons
# ──────────────────────────────────────────────────────────────────────────────


THEME_BOOT = (
    "(function(){try{var t=localStorage.getItem('hcs-cps-theme');"
    "if(t!=='light'&&t!=='dark'){t=window.matchMedia&&"
    "window.matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light';}"
    "document.documentElement.setAttribute('data-theme',t);}catch(e){"
    "document.documentElement.setAttribute('data-theme','light');}})();"
)

MARK_SVG = """
<svg class="brand-mark-svg" viewBox="0 0 64 64" aria-hidden="true" focusable="false">
  <rect x="1" y="1" width="62" height="62" rx="16" fill="currentColor"/>
  <path d="M17 21.5 29.5 32 17 42.5" fill="none" stroke="#fff" stroke-width="4.4" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M32.5 42.5H47" fill="none" stroke="#fff" stroke-width="4.4" stroke-linecap="round"/>
</svg>
""".strip()

SEARCH_ICON = (
    '<svg class="search-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
    '<circle cx="10.8" cy="10.8" r="6.6" fill="none" stroke="currentColor" stroke-width="1.9"/>'
    '<path d="m16 16 4.6 4.6" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"/>'
    "</svg>"
)

MOON_ICON = (
    '<svg class="icon-moon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
    '<path d="M20.2 14.8A8.7 8.7 0 0 1 9.2 3.8a8.7 8.7 0 1 0 11 11Z" '
    'fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/></svg>'
)
SUN_ICON = (
    '<svg class="icon-sun" viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
    '<circle cx="12" cy="12" r="4" fill="none" stroke="currentColor" stroke-width="1.8"/>'
    '<path d="M12 2.7v2.1M12 19.2v2.1M2.7 12h2.1M19.2 12h2.1M5.4 5.4l1.5 1.5M17.1 17.1l1.5 1.5M18.6 5.4l-1.5 1.5M6.9 17.1l-1.5 1.5" '
    'fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>'
)

ALERT_ICON = (
    '<svg class="callout-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
    '<path d="M10.3 3.9 2.4 17.6A2 2 0 0 0 4.1 20.6h15.8a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z" '
    'fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/>'
    '<path d="M12 9v4.6" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"/>'
    '<circle cx="12" cy="16.8" r="1.05" fill="currentColor"/></svg>'
)

INFO_ICON = (
    '<svg class="callout-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
    '<circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="1.7"/>'
    '<path d="M12 10.5v5" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"/>'
    '<circle cx="12" cy="7.4" r="1.05" fill="currentColor"/></svg>'
)


def theme_toggle() -> str:
    return (
        '<button class="theme-toggle" id="theme-toggle" type="button" '
        'aria-label="切换深浅色主题" title="切换深浅色主题">'
        + MOON_ICON + SUN_ICON + "</button>"
    )


def brand_home(root: str) -> str:
    return (
        f'<a class="brand-home" href="{root}index.html" aria-label="HCS CPS 命令搜索引擎首页">'
        f'<span class="brand-mark">{MARK_SVG}</span>'
        '<span class="brand-copy">'
        '<span class="brand-name">HCS<span class="brand-dot">·</span>CPS</span>'
        '<span class="brand-tagline">命令搜索引擎<span class="brand-en">COMMAND SEARCH</span></span>'
        "</span></a>"
    )


def brand_compact(root: str) -> str:
    return (
        f'<a class="brand-compact" href="{root}index.html" aria-label="HCS CPS 命令搜索引擎首页">'
        f'<span class="brand-mark">{MARK_SVG}</span>'
        '<span class="brand-compact-name">HCS<span>·</span>CPS</span>'
        '<span class="brand-compact-sub">命令搜索</span>'
        "</a>"
    )


def search_form(root: str, autofocus: bool = False) -> str:
    return f"""
<form class="site-search" id="site-search" role="search" autocomplete="off">
  <div class="search-box">
    {SEARCH_ICON}
    <input id="query" name="q" type="text" placeholder="搜索 CPS 命令、参数或场景…" aria-label="搜索 CPS 命令、参数或场景" inputmode="search" enterkeyhint="search" spellcheck="false" autocapitalize="off" aria-controls="result" aria-expanded="false" aria-autocomplete="list"{' autofocus' if autofocus else ''}>
    <kbd class="search-hint" aria-hidden="true">/</kbd>
    <button class="search-btn" id="search_btn" type="submit">搜索</button>
  </div>
  <div id="result" class="search-list" role="listbox" aria-label="搜索建议" hidden></div>
</form>
""".strip()


def site_header(root: str, active: str = "") -> str:
    def nav_class(key: str) -> str:
        return "site-nav-link" + (" is-active" if active == key else "")

    return f"""
<header class="site-header">
  <div class="header-inner">
    {brand_compact(root)}
    {search_form(root)}
    <nav class="site-nav" aria-label="主导航">
      <a class="{nav_class('commands')}" href="{root}hot.html"{' aria-current="page"' if active == 'commands' else ''}>全部命令</a>
      <a class="{nav_class('manual')}" href="{root}manual/index.html"{' aria-current="page"' if active == 'manual' else ''}>手册</a>
      {theme_toggle()}
    </nav>
  </div>
</header>
"""


def site_footer(home: bool = False) -> str:
    return f"""
<footer class="site-footer{' is-home-footer' if home else ''}">
  <p class="footer-favorite">收藏本站请使用 <kbd>Ctrl</kbd><span>+</span><kbd>D</kbd><span class="footer-or">或</span><kbd>⌘</kbd><span>+</span><kbd>D</kbd></p>
  <p class="footer-meta">收录 49 条 CPS 命令 · 11 个手册章节<span class="dot-sep">·</span>完全离线可用</p>
  <p class="footer-disclaimer">仅用于命令速查，不替代对应版本的华为正式运维文档与现场变更流程。</p>
</footer>
"""


def page_shell(
    *,
    root: str,
    title: str,
    description: str,
    body: str,
    body_class: str = "",
    active: str = "",
    home: bool = False,
) -> str:
    header = "" if home else site_header(root, active)
    return f"""<!doctype html>
<html lang="zh-CN" data-theme="light">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light dark">
  <meta name="description" content="{esc(description)}">
  <title>{esc(title)}</title>
  <link rel="icon" type="image/svg+xml" href="{root}favicon.svg">
  <script>{THEME_BOOT}</script>
  <link rel="stylesheet" href="{root}css/pygments.css">
  <link rel="stylesheet" href="{root}css/site.css">
</head>
<body class="{esc(body_class)}" data-root="{esc(root)}">
  <a class="skip-link" href="#main-content">跳到主要内容</a>
  {header}
  {body}
  {site_footer(home)}
  <script src="{root}data/search-index.js" defer></script>
  <script src="{root}js/search.js" defer></script>
  <script src="{root}js/app.js" defer></script>
</body>
</html>
"""


def badge(risk: str, label: str | None = None) -> str:
    return f'<span class="badge risk-{esc(risk)}">{esc(label or RISK_LABELS[risk])}</span>'


# ──────────────────────────────────────────────────────────────────────────────
# Search index
# ──────────────────────────────────────────────────────────────────────────────


def build_section_index(chapter: dict):
    root = lh.fragment_fromstring(chapter["rendered"], create_parent="div")
    headings = root.xpath(".//h1|.//h2|.//h3")
    chapter_title = headings[0].text_content().strip() if headings else chapter["source_title"]
    items = []
    for heading in headings:
        tag = heading.tag
        level = int(tag[1])
        title = re.sub(r"\s+", " ", heading.text_content()).strip()
        heading_id = heading.get("id") or ""
        parts = []
        for sibling in heading.itersiblings():
            if isinstance(sibling.tag, str) and re.fullmatch(r"h[1-6]", sibling.tag):
                if int(sibling.tag[1]) <= level:
                    break
            parts.append(text_with_spacing(sibling))
        body_text = re.sub(r"\s+", " ", " ".join(parts)).strip()
        path = chapter["page_path"] + (f"#{heading_id}" if heading_id and level > 1 else "")
        items.append(
            {
                "title": title,
                "path": path,
                "chapterTitle": chapter_title,
                "chapterNumber": chapter["number"],
                "level": level,
                "text": body_text,
            }
        )
    return items


def build_command(row: dict, rows: list[dict], blocks: list[dict], chapters: list[dict]):
    name = row["name"]
    meta = COMMAND_META[name]
    slug = name.replace(" ", "-")
    alias = name.split(" ", 1)[1] if name.startswith("cps ") else name

    usages: list[str] = []
    all_descriptions: list[str] = []
    notes: list[str] = []
    for detail in rows:
        for usage in detail["usages"]:
            if usage not in usages:
                usages.append(usage)
        desc = detail["description"].strip()
        if desc and desc not in all_descriptions:
            all_descriptions.append(desc)
        note = detail["note"].strip()
        if note and note not in notes:
            notes.append(note)

    if name in {
        "cps hostcfg-item-add", "cps hostcfg-item-update", "cps hostcfg-item-delete",
        "cps host-template-instance-operate",
    }:
        chosen_descriptions = all_descriptions
    else:
        chosen_descriptions = [max(all_descriptions, key=len)] if all_descriptions else []

    def block_mentions(code: str) -> bool:
        if name.startswith("cps "):
            pattern = r"(?<![\w-])" + re.escape(name) + r"(?=\s|$)"
        else:
            pattern = r"(?<![\w-])" + re.escape(name) + r"(?=[\s.]|$)"
        return re.search(pattern, code) is not None

    related_blocks = [block for block in blocks if block_mentions(block["code"])]
    example_blocks = sorted(related_blocks, key=lambda block: (len(block["code"]), block["id"]))[:4]
    flags = extract_flags(usages)

    section_number = re.match(r"^(\d+(?:\.\d+)?)", row["sections"]).group(1)
    major = int(section_number.split(".")[0])
    chapter = next(ch for ch in chapters if ch["number"] == major)
    if "." in section_number:
        section_id = "sec-" + section_number.replace(".", "-")
        section_path = chapter["page_path"] + "#" + section_id
        section = next((h for h in chapter["headings"] if h["id"] == section_id), None)
    else:
        section_path = chapter["page_path"]
        section = chapter["headings"][0] if chapter["headings"] else None
    section_title = section["title"] if section else f"{major}. {chapter['source_title']}"

    examples_text = "\n".join(block["code"] for block in example_blocks)
    search_parts = [
        name, alias, row["summary"], row["summary"], meta["keywords"],
        GROUP_LABELS[meta["group"]], RISK_LABELS[meta["risk"]],
        section_title, "\n".join(chosen_descriptions), "\n".join(notes),
        "\n".join(usages), " ".join(flags), meta["warning"], meta["info"],
        examples_text,
    ]
    search_text = plain_for_search(" \n ".join(part for part in search_parts if part))
    description_plain = plain_for_search(" ".join(chosen_descriptions))

    return {
        "name": name,
        "alias": alias,
        "slug": slug,
        "path": f"c/{slug}.html",
        "summary": row["summary"],
        "risk": meta["risk"],
        "riskLabel": RISK_LABELS[meta["risk"]],
        "group": meta["group"],
        "groupLabel": GROUP_LABELS[meta["group"]],
        "commit": bool(meta["commit"]),
        "flags": flags,
        "keywords": meta["keywords"],
        "usage": usages[0] if usages else "",
        "usages": usages,
        "descriptions": chosen_descriptions,
        "notes": notes,
        "warning": meta["warning"],
        "info": meta["info"],
        "related": meta["related"],
        "sectionNumber": section_number,
        "sectionTitle": section_title,
        "sectionPath": section_path,
        "chapterTitle": chapter["source_title"],
        "chapterNumber": major,
        "examples": example_blocks,
        "descriptionPlain": description_plain,
        "searchText": search_text,
        "order": row["_order"],
    }


def public_command(cmd: dict) -> dict:
    keys = [
        "name", "alias", "slug", "path", "summary", "risk", "riskLabel", "group",
        "groupLabel", "commit", "flags", "keywords", "usage", "descriptionPlain",
        "searchText",
    ]
    return {key: cmd[key] for key in keys}


# ──────────────────────────────────────────────────────────────────────────────
# HTML page renderers
# ──────────────────────────────────────────────────────────────────────────────


def render_home() -> str:
    body = f"""
<div class="home-corner">{theme_toggle()}</div>
<main class="home-main" id="main-content">
  <div class="home-hero">
    <h1 class="home-brand">{brand_home('')}</h1>
    <p class="home-intro">查命令、查参数、查回显，一搜就到。</p>
  </div>
  <div class="home-search">
    {search_form('', autofocus=True)}
    <div class="quick-searches" aria-label="热门搜索">
      <span class="quick-label">试试</span>
      <button class="quick-chip" type="button" data-query="template-list">template-list</button>
      <button class="quick-chip" type="button" data-query="--host">--host</button>
      <button class="quick-chip" type="button" data-query="hostcfg">hostcfg</button>
      <button class="quick-chip" type="button" data-query="commit">commit</button>
      <button class="quick-chip" type="button" data-query="避坑清单">避坑清单</button>
    </div>
  </div>
  <nav class="home-actions" aria-label="开始浏览">
    <a class="home-action" href="hot.html"><span>浏览全部命令</span><span class="home-action-count">49</span></a>
    <a class="home-action" href="manual/index.html"><span>阅读完整手册</span><span class="home-action-count">11 章</span></a>
  </nav>
  <p class="home-local"><span class="local-dot" aria-hidden="true"></span>本地离线检索，查询不会离开这台电脑</p>
  <noscript><p class="noscript-note">搜索需要启用 JavaScript；也可以直接<a href="hot.html">浏览全部命令</a>或打开<a href="manual/index.html">完整手册</a>。</p></noscript>
</main>
"""
    return page_shell(
        root="",
        title="HCS-CPS 命令搜索引擎",
        description="HCS / FusionSphere OpenStack CPS 命令离线搜索：49 条命令、11 个手册章节，按命令名、参数、中文场景快速检索。",
        body=body,
        body_class="home-page",
        home=True,
    )


def render_hot(commands: list[dict]) -> str:
    grouped: OrderedDict[str, list[dict]] = OrderedDict((key, []) for key in GROUP_ORDER)
    for cmd in commands:
        grouped[cmd["group"]].append(cmd)
    group_html = []
    for key in GROUP_ORDER:
        items = grouped[key]
        if not items:
            continue
        rows = []
        for cmd in items:
            rows.append(
                f'<li><a class="cmd-row" href="{cmd["path"]}">'
                '<span class="cmd-row-main">'
                f'<code class="cmd-row-name">{esc(cmd["name"])}</code>'
                f'<span class="cmd-row-summary">{esc(strip_md_inline(cmd["summary"]))}</span>'
                "</span>"
                f'{badge(cmd["risk"], cmd["riskLabel"])}'
                '<span class="cmd-row-arrow" aria-hidden="true">→</span>'
                "</a></li>"
            )
        group_html.append(
            f'<section class="cmd-group" aria-labelledby="group-{key}">'
            f'<div class="cmd-group-head"><h2 id="group-{key}">{esc(GROUP_LABELS[key])}</h2>'
            f'<span class="cmd-group-count">{len(items)} 条</span></div>'
            f'<ul class="cmd-group-list">{"".join(rows)}</ul>'
            "</section>"
        )
    body = f"""
<main class="page-main inventory-page" id="main-content">
  <header class="inventory-hero">
    <p class="eyebrow">COMMAND INDEX <span aria-hidden="true">/</span> 2026.12</p>
    <h1>全部命令</h1>
    <p class="page-lead">49 条 CPS 命令，按使用场景分组。先看只读查询，再看写操作；高风险命令已单独标记。</p>
  </header>
  <div class="inventory-hint">
    <span class="hint-key"><kbd>/</kbd> 聚焦搜索</span>
    <span class="hint-key"><kbd>↑</kbd><kbd>↓</kbd> 选择建议</span>
    <span class="hint-key"><kbd>Ctrl</kbd> + <kbd>K</kbd> 搜索</span>
  </div>
  {''.join(group_html)}
  <div class="inventory-note">
    <strong>不知道从哪条开始？</strong>
    <span>先读<a href="manual/chapter-01.html#chapter-01">使用前必读</a>，或直接翻<a href="manual/chapter-08.html#chapter-08">高频场景</a>与<a href="manual/chapter-10.html#chapter-10">避坑清单</a>。</span>
  </div>
</main>
"""
    return page_shell(
        root="",
        title="全部命令 · HCS-CPS 命令搜索引擎",
        description="HCS CPS 命令速查索引：49 条命令按服务与实例、角色与主机、hostcfg、网络与 POD、提交、版本分组，标注只读和写操作。",
        body=body,
        body_class="inner-page inventory-body",
        active="commands",
    )


def render_list_page() -> str:
    body = """
<main class="page-main results-page" id="main-content">
  <header class="results-hero">
    <p class="eyebrow">SEARCH <span aria-hidden="true">/</span> 离线检索</p>
    <h1>搜索结果</h1>
    <p class="page-lead" id="results_summary">输入关键词，搜索 49 条命令与 11 个手册章节。</p>
  </header>
  <div id="search_list_result" class="search-results" aria-live="polite"></div>
  <noscript><p class="noscript-note">搜索需要启用 JavaScript。可先<a href="hot.html">浏览全部命令</a>或打开<a href="manual/index.html">完整手册</a>。</p></noscript>
</main>
"""
    return page_shell(
        root="",
        title="搜索结果 · HCS-CPS 命令搜索引擎",
        description="在 HCS-CPS 命令手册中检索命令、参数、回显字段与操作场景。",
        body=body,
        body_class="inner-page results-body",
    )


def render_manual_index(chapters: list[dict], intro_html: str, source_title: str) -> str:
    rows = []
    for chapter in chapters:
        rows.append(
            f'<li><a class="manual-chapter" href="{chapter["filename"]}">'
            f'<span class="manual-chapter-num">{chapter["number_str"]}</span>'
            '<span class="manual-chapter-copy">'
            f'<span class="manual-chapter-title">{esc(chapter["source_title"])}</span>'
            f'<span class="manual-chapter-summary">{esc(chapter["summary"])}</span>'
            "</span>"
            '<span class="manual-chapter-arrow" aria-hidden="true">→</span>'
            "</a></li>"
        )
    body = f"""
<main class="page-main manual-index" id="main-content">
  <header class="manual-hero">
    <p class="eyebrow">HCS-CPS FIELD MANUAL <span aria-hidden="true">/</span> {DATA_DATE}</p>
    <h1>{esc(source_title)}</h1>
    <p class="page-lead">49 条命令、真实回显字段与高频场景，整理成一份可离线检索的现场手册。</p>
  </header>
  <section class="manual-intro markdown-body" aria-label="手册说明">
    {intro_html}
  </section>
  <section class="manual-toc" aria-labelledby="manual-toc-title">
    <div class="manual-toc-head">
      <h2 id="manual-toc-title">手册目录</h2>
      <span>11 章</span>
    </div>
    <ol class="manual-chapter-list">{''.join(rows)}</ol>
  </section>
  <aside class="manual-start-tip">
    <span class="tip-mark" aria-hidden="true">!</span>
    <div><strong>第一次用 CPS？</strong><span>先读<a href="chapter-01.html#chapter-01">使用前必读</a>的“三条铁律”，再看<a href="chapter-10.html#chapter-10">避坑清单</a>。任何写操作都以对应版本官方步骤和现场变更为准。</span></div>
  </aside>
</main>
"""
    return page_shell(
        root="../",
        title="HCS-CPS 命令速查手册 · 完整目录",
        description="HCS 8.x FusionSphere OpenStack CPS 命令速查手册：登录与三条铁律、服务与组件、角色与主机、hostcfg、网络平面、高频场景、回显字段与避坑清单。",
        body=body,
        body_class="inner-page manual-index-body",
        active="manual",
    )


def chapter_toc_html(items: list[dict]) -> str:
    if not items:
        return ""
    links = []
    for item in items:
        depth = 2 if item["level"] == 2 else 3
        links.append(
            f'<li class="chapter-toc-item level-{depth}"><a href="#{item["id"]}">{esc(item["title"])}</a></li>'
        )
    return (
        '<details class="chapter-toc">'
        f'<summary><span class="toc-summary-label">本章目录</span>'
        f'<span class="toc-summary-count">{len(items)} 个小节</span>'
        '<span class="toc-chevron" aria-hidden="true">⌄</span></summary>'
        f'<ol class="chapter-toc-list">{"".join(links)}</ol></details>'
    )


def render_chapter_page(chapter: dict, chapters: list[dict]) -> str:
    toc = chapter_toc_html(chapter["toc"])
    article_html = chapter["rendered_with_toc"]
    number = chapter["number"]
    position = next(i for i, item in enumerate(chapters) if item["number"] == number)
    pager_parts = []
    if position > 0:
        prev = chapters[position - 1]
        pager_parts.append(
            f'<a class="chapter-pager-link prev" href="{prev["filename"]}">'
            '<span class="pager-direction">← 上一章</span>'
            f'<strong>{esc(prev["source_title"])}</strong></a>'
        )
    else:
        pager_parts.append('<span class="chapter-pager-spacer"></span>')
    if position + 1 < len(chapters):
        nxt = chapters[position + 1]
        pager_parts.append(
            f'<a class="chapter-pager-link next" href="{nxt["filename"]}">'
            '<span class="pager-direction">下一章 →</span>'
            f'<strong>{esc(nxt["source_title"])}</strong></a>'
        )
    body = f"""
<main class="page-main chapter-page" id="main-content">
  <div class="context-bar">
    <a class="back-link" href="index.html"><span aria-hidden="true">←</span> 手册目录</a>
    <span class="context-position">第 {number} 章 / 共 11 章</span>
  </div>
  <article class="markdown-body chapter-body">{article_html}</article>
  <nav class="chapter-pager" aria-label="章节翻页">{''.join(pager_parts)}</nav>
</main>
"""
    return page_shell(
        root="../",
        title=f"{number}. {chapter['source_title']} · HCS-CPS 手册",
        description=chapter["summary"],
        body=body,
        body_class="inner-page chapter-page-body",
        active="manual",
    )


def risk_callout(cmd: dict) -> str:
    meta_warning = cmd["warning"]
    info = cmd["info"]
    parts = []
    if meta_warning:
        danger = cmd["risk"] in {"critical", "mixed"} or cmd["risk"] == "high"
        title = {
            "write": "写操作提醒",
            "high": "高风险写操作",
            "critical": "极高风险写操作",
            "mixed": "高危 · 读写混合",
        }.get(cmd["risk"], "注意事项")
        commit_line = ""
        if cmd["commit"] and cmd["name"] != "cps commit":
            commit_line = (
                '<p class="callout-commit"><strong>提交提示：</strong>这类变更通常需要按手册流程执行 '
                "<code>cps commit</code>；提交后等待同步并回查，必要时按文档重启组件。</p>"
            )
        parts.append(
            f'<div class="callout {"callout-danger" if danger else "callout-warning"}" role="note">'
            f"{ALERT_ICON}<div class=\"callout-content\">"
            f'<p class="callout-title">{title}</p>'
            f'<p>{esc(meta_warning)}</p>{commit_line}</div></div>'
        )
    if info:
        parts.append(
            '<div class="callout callout-info" role="note">'
            f"{INFO_ICON}<div class=\"callout-content\">"
            '<p class="callout-title">使用提示</p>'
            f"<p>{esc(info)}</p></div></div>"
        )
    return "".join(parts)


def render_command_page(cmd: dict, commands: list[dict]) -> str:
    name = cmd["name"]
    root = "../"
    name_match = re.match(r"^(cps)(?=\s|-)", name)
    if name_match:
        name_html = (
            '<span class="cmd-root">cps</span>'
            + esc(name[len(name_match.group(1)):])
        )
    else:
        name_html = esc(name)
    examples_context = " ".join(filter(None, [cmd["warning"], cmd["info"]]))
    kicker_parts = [badge(cmd["risk"], cmd["riskLabel"])]
    if cmd["commit"]:
        kicker_parts.append('<span class="meta-pill commit-pill">需 <code>cps commit</code></span>')
    if not name.startswith("cps "):
        kicker_parts.append('<span class="meta-pill helper-pill">配套 helper</span>')
    kicker_parts.append(
        f'<a class="kicker-source" href="../{cmd["sectionPath"]}">手册 §{esc(cmd["sectionNumber"])}</a>'
    )
    kicker = '<span class="kicker-dot" aria-hidden="true">·</span>'.join(kicker_parts)
    banner = risk_callout(cmd)

    description_html = "".join(render_markdown(desc) for desc in cmd["descriptions"])
    notes_html = ""
    if cmd["notes"]:
        note_items = "".join(f"<li>{render_inline(note)}</li>" for note in cmd["notes"])
        notes_html = f'<div class="manual-notes"><p class="manual-notes-label">手册备注</p><ul>{note_items}</ul></div>'

    syntax_blocks = "".join(code_block(usage) for usage in cmd["usages"])
    is_example_syntax = name.startswith("cps hostcfg-item-")
    if is_example_syntax:
        syntax_intro = '<p class="section-hint">下面每一段都是原手册表格中的<b>示例写法</b>，不是通用参数全集；字段、顺序与可用组合以对应版本官方文档为准。</p>'
    else:
        syntax_intro = ""
    has_ellipsis = any("..." in usage for usage in cmd["usages"])
    syntax_hint = ""
    if has_ellipsis:
        syntax_hint = (
            '<p class="section-hint">原手册用 <code>...</code> 省略了部分参数。完整的位置参数与可选参数，以本机 '
            f'<code>{esc(name)} --help</code> 和对应版本文档为准。</p>'
        )
    flags_html = ""
    if cmd["flags"]:
        chips = "".join(f"<code>{esc(flag)}</code>" for flag in cmd["flags"])
        flags_html = (
            '<h3 id="flags">语法中出现的参数</h3>'
            '<p class="section-hint">这些参数出现在手册记录的语法或示例中，便于反查；参数含义和组合限制以官方帮助为准。</p>'
            f'<div class="flag-cloud">{chips}</div>'
        )

    examples_html = ""
    if cmd["examples"]:
        blocks = []
        for block in cmd["examples"]:
            heading = esc(block["heading"] or "手册示例")
            blocks.append(
                '<div class="manual-example">'
                f'<p class="example-context"><span>摘自手册</span>{heading}</p>'
                f'{code_block(block["code"], block["language"] or "bash")}'
                "</div>"
            )
        examples_html = "".join(blocks)
    else:
        examples_html = (
            '<p class="section-hint empty-examples">原手册没有为这条命令单列代码示例。可先看上面的语法写法，或到所在章节查看相邻命令与注意事项。</p>'
        )

    related_html = ""
    if cmd["related"]:
        links = []
        by_name = {item["name"]: item for item in commands}
        for related_name in cmd["related"]:
            related = by_name.get(related_name)
            if not related:
                continue
            links.append(
                f'<a class="related-link" href="{related["slug"]}.html"><code>{esc(related_name)}</code><span aria-hidden="true">→</span></a>'
            )
        if links:
            related_html = '<h3 id="related">相关命令</h3><div class="related-links">' + "".join(links) + "</div>"

    position = next(i for i, item in enumerate(commands) if item["name"] == name)
    pager = []
    if position > 0:
        prev = commands[position - 1]
        pager.append(
            f'<a class="cmd-pager-link prev" href="{prev["slug"]}.html">'
            '<span class="pager-direction">← 上一条</span>'
            f'<code>{esc(prev["name"])}</code></a>'
        )
    else:
        pager.append('<span class="cmd-pager-spacer"></span>')
    if position + 1 < len(commands):
        nxt = commands[position + 1]
        pager.append(
            f'<a class="cmd-pager-link next" href="{nxt["slug"]}.html">'
            '<span class="pager-direction">下一条 →</span>'
            f'<code>{esc(nxt["name"])}</code></a>'
        )
    else:
        pager.append('<span class="cmd-pager-spacer"></span>')

    # page_path is root-relative ("manual/chapter-03.html"); command pages live
    # one directory below the site root, so prepend a single "../" below.
    chapter_link = f'manual/chapter-{cmd["chapterNumber"]:02d}.html'
    body = f"""
<main class="page-main command-page" id="main-content">
  <div class="command-context">
    <a class="back-link" href="../hot.html"><span aria-hidden="true">←</span> 全部命令</a>
    <span class="context-position">{esc(cmd["groupLabel"])}</span>
  </div>
  <article class="command-doc">
    <header class="command-hero">
      <div class="command-kicker">{kicker}</div>
      <h1 class="command-title">{name_html}</h1>
      <p class="command-lead">{esc(strip_md_inline(cmd["summary"]))}</p>
      {banner}
    </header>
    <div class="markdown-body command-body">
      <h2 id="notes">补充说明</h2>
      {description_html}
      {notes_html}
      <h2 id="syntax">语法</h2>
      {syntax_intro}
      {syntax_blocks}
      {syntax_hint}
      {flags_html}
      <h2 id="examples">手册示例</h2>
      {examples_html}
      <h2 id="context">所在章节</h2>
      <p>这条命令在手册中的主要出处是 <a href="../{cmd["sectionPath"]}">{esc(cmd["sectionTitle"])}</a>。完整上下文、注意事项与相邻命令请阅读<a href="../{chapter_link}">第 {cmd["chapterNumber"]} 章 · {esc(cmd["chapterTitle"])}</a>。</p>
      {related_html}
    </div>
    <nav class="command-pager" aria-label="命令翻页">{''.join(pager)}</nav>
  </article>
</main>
"""
    return page_shell(
        root=root,
        title=f"{name} · 参数、语法与示例 · HCS-CPS",
        description=strip_md_inline(cmd["summary"]) + " 查看语法、参数、回显、注意事项和手册示例。",
        body=body,
        body_class="inner-page command-page-body",
        active="commands",
    )


# ──────────────────────────────────────────────────────────────────────────────
# Static assets that depend on build output
# ──────────────────────────────────────────────────────────────────────────────


FAVICON = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <rect width="64" height="64" rx="16" fill="#c7000b"/>
  <path d="M17 21.5 29.5 32 17 42.5" fill="none" stroke="#fff" stroke-width="4.4" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M32.5 42.5H47" fill="none" stroke="#fff" stroke-width="4.4" stroke-linecap="round"/>
</svg>
"""


def write_text(path: Path, value: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value, encoding="utf-8", newline="\n")


def generate_pygments_css():
    light = HtmlFormatter(style="friendly").get_style_defs(".codehilite")
    dark = HtmlFormatter(style="github-dark").get_style_defs('[data-theme="dark"] .codehilite')
    header = "/* Generated by build.py from Pygments styles: friendly + github-dark */\n"
    return header + light + "\n\n" + dark + "\n"


def main():
    text = MANUAL.read_text(encoding="utf-8")
    source_title, intro_md, raw_chapters = split_manual(text)
    intro_html = render_markdown(intro_md)
    chapters = [prepare_chapter(chapter) for chapter in raw_chapters]

    for chapter in chapters:
        rendered = render_markdown(chapter["markdown"])
        chapter["rendered"] = rendered
        chapter["toc"] = [h for h in chapter["headings"] if h["orig_level"] >= 3]
        toc_html = chapter_toc_html(chapter["toc"])
        if toc_html:
            chapter["rendered_with_toc"] = rendered.replace("</h1>", "</h1>\n" + toc_html, 1)
        else:
            chapter["rendered_with_toc"] = rendered

    index_rows = parse_index_rows(text)
    names = {row["name"] for row in index_rows}
    missing_meta = names - set(COMMAND_META)
    extra_meta = set(COMMAND_META) - names
    if missing_meta or extra_meta:
        raise SystemExit(f"metadata mismatch: missing={sorted(missing_meta)} extra={sorted(extra_meta)}")
    if len(index_rows) != 49 or len(names) != 49:
        raise SystemExit(f"expected 49 unique commands, got {len(index_rows)} rows / {len(names)} unique")
    for order, row in enumerate(index_rows):
        row["_order"] = order

    details = parse_detail_rows(text, names)
    absent = [name for name, rows in details.items() if not rows]
    for name in absent:
        fallback = COMMAND_FALLBACK.get(name)
        if not fallback:
            raise SystemExit(f"commands without detail rows or fallback: {name}")
        for i, description in enumerate(fallback["descriptions"]):
            details[name].append(
                {
                    "line": 0,
                    "usages": fallback["usages"] if i == 0 else [],
                    "description": description,
                    "note": fallback["notes"][0]
                    if i == 0 and fallback.get("notes") else "",
                }
            )
    blocks = extract_code_blocks(text)
    commands = [
        build_command(row, details[row["name"]], blocks, chapters)
        for row in index_rows
    ]

    sections = []
    for chapter in chapters:
        sections.extend(build_section_index(chapter))
    # Chapter heading text from rendered HTML is enough for the UI; keep order.
    index_data = {
        "meta": {
            "sourceTitle": source_title,
            "sourceDate": DATA_DATE,
            "commandCount": len(commands),
            "chapterCount": len(chapters),
            "riskLabels": RISK_LABELS,
        },
        "commands": [public_command(cmd) for cmd in commands],
        "sections": sections,
    }
    write_text(
        BASE / "data" / "search-index.js",
        "/* Generated by build.py — do not edit by hand. */\nwindow.HCS_SEARCH = "
        + json.dumps(index_data, ensure_ascii=False, separators=(",", ":"))
        + ";\n",
    )
    write_text(BASE / "css" / "pygments.css", generate_pygments_css())
    write_text(BASE / "favicon.svg", FAVICON)

    # ── Top-level and generated pages ────────────────────────────────────
    write_text(BASE / "index.html", render_home())
    write_text(BASE / "hot.html", render_hot(commands))
    write_text(BASE / "list.html", render_list_page())
    write_text(BASE / "manual" / "index.html", render_manual_index(chapters, intro_html, source_title))
    for chapter in chapters:
        write_text(BASE / "manual" / chapter["filename"], render_chapter_page(chapter, chapters))
    for cmd in commands:
        write_text(BASE / "c" / f'{cmd["slug"]}.html', render_command_page(cmd, commands))

    # Lightweight build manifest for tests / future maintenance.
    manifest = {
        "sourceTitle": source_title,
        "sourceDate": DATA_DATE,
        "sourceSha256": __import__("hashlib").sha256(MANUAL.read_bytes()).hexdigest(),
        "commands": [
            {
                "name": c["name"],
                "slug": c["slug"],
                "risk": c["risk"],
                "group": c["group"],
                "examples": len(c["examples"]),
                "sourceSection": c["sectionNumber"],
            }
            for c in commands
        ],
        "chapters": [
            {"number": c["number"], "title": c["source_title"], "file": c["filename"], "sections": len(c["toc"])}
            for c in chapters
        ],
        "sections": len(sections),
        "examples": len(blocks),
    }
    write_text(BASE / "build-manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    print(f"Built {len(commands)} command pages, {len(chapters)} chapter pages, {len(sections)} searchable sections")
    print(f"Commands with examples: {sum(1 for c in commands if c['examples'])}; source code blocks: {len(blocks)}")
    counts = {risk: sum(1 for c in commands if c["risk"] == risk) for risk in RISK_LABELS}
    print("Risk counts:", counts)


if __name__ == "__main__":
    main()
