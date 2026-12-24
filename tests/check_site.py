#!/usr/bin/env python3
"""Offline integrity checks for every generated page and local reference.

Uses only the Python standard library. Run from any directory:
    python tests/check_site.py
"""

from __future__ import annotations

import hashlib
import json
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[1]
EXTERNAL_SCHEMES = {"http", "https", "mailto", "tel", "data", "javascript", "blob"}


class PageInspector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ids: list[str] = []
        self.duplicate_ids: list[str] = []
        self.references: list[tuple[str, str]] = []
        self.lang: str | None = None
        self.has_viewport = False
        self.title_parts: list[str] = []
        self._in_title = False
        self.external_subresources: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "html":
            self.lang = values.get("lang")
        if tag == "meta" and (values.get("name") or "").lower() == "viewport":
            self.has_viewport = True
        element_id = values.get("id")
        if element_id:
            if element_id in self.ids:
                self.duplicate_ids.append(element_id)
            self.ids.append(element_id)
        if tag == "title":
            self._in_title = True
        for attr in ("href", "src"):
            value = values.get(attr)
            if value is None:
                continue
            self.references.append((tag, value.strip()))
            scheme = urlsplit(value.strip()).scheme.lower()
            is_runtime_asset = attr == "src" or tag == "link"
            if is_runtime_asset and scheme in {"http", "https", "blob"}:
                self.external_subresources.append(f"<{tag} {attr}={value!r}>")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)


def load_index(errors: list[str]) -> dict:
    data_file = ROOT / "data" / "search-index.js"
    if not data_file.is_file():
        errors.append("missing data/search-index.js")
        return {}
    text = data_file.read_text(encoding="utf-8")
    marker = "window.HCS_SEARCH = "
    start = text.find(marker)
    if start == -1:
        errors.append("search-index.js does not contain the expected window.HCS_SEARCH assignment")
        return {}
    payload = text[start + len(marker) : text.rfind("}") + 1]
    try:
        return json.loads(payload)
    except json.JSONDecodeError as exc:
        errors.append(f"search-index.js is not valid JSON: {exc}")
        return {}


def main() -> int:
    errors: list[str] = []
    html_files = sorted(ROOT.glob("*.html")) + sorted((ROOT / "c").glob("*.html")) + sorted(
        (ROOT / "manual").glob("*.html")
    )
    pages: dict[Path, PageInspector] = {}
    local_references = 0
    external_anchor_links = 0

    for path in html_files:
        inspector = PageInspector()
        inspector.feed(path.read_text(encoding="utf-8"))
        pages[path.resolve()] = inspector
        relative = path.relative_to(ROOT).as_posix()
        if inspector.lang != "zh-CN":
            errors.append(f"{relative}: expected <html lang=\"zh-CN\">, got {inspector.lang!r}")
        if not inspector.has_viewport:
            errors.append(f"{relative}: missing viewport meta")
        if not "".join(inspector.title_parts).strip():
            errors.append(f"{relative}: missing <title>")
        if inspector.duplicate_ids:
            errors.append(f"{relative}: duplicate ids {inspector.duplicate_ids[:5]}")
        for subresource in inspector.external_subresources:
            errors.append(f"{relative}: runtime resource is not local: {subresource}")

    for path, inspector in pages.items():
        relative = path.relative_to(ROOT.resolve()).as_posix()
        for tag, raw_value in inspector.references:
            parsed = urlsplit(raw_value)
            scheme = parsed.scheme.lower()
            if scheme in EXTERNAL_SCHEMES or raw_value.startswith("//"):
                if scheme in {"http", "https"}:
                    external_anchor_links += 1
                continue
            if scheme == "file":
                errors.append(f"{relative}: absolute file URL breaks relocatable distribution: {raw_value}")
                continue
            if not parsed.path:
                target = path
            else:
                decoded_path = unquote(parsed.path)
                if decoded_path.startswith("/"):
                    errors.append(f"{relative}: root-relative URL does not work from file://: {raw_value}")
                    continue
                target = (path.parent / decoded_path).resolve()
            try:
                target.relative_to(ROOT.resolve())
            except ValueError:
                errors.append(f"{relative}: local reference escapes project root: {raw_value}")
                continue
            if not target.is_file():
                errors.append(f"{relative}: missing local target: <{tag}> {raw_value}")
                continue
            local_references += 1
            if parsed.fragment and target in pages:
                fragment = unquote(parsed.fragment)
                if fragment not in pages[target].ids:
                    errors.append(f"{relative}: missing anchor #{fragment} in {target.name} ({raw_value})")

    expected_pages = {
        "index.html": "home",
        "hot.html": "all commands",
        "list.html": "results",
        "manual/index.html": "manual index",
    }
    for name in expected_pages:
        if not (ROOT / name).is_file():
            errors.append(f"missing {name}")
    c_pages = sorted((ROOT / "c").glob("*.html"))
    chapter_pages = sorted((ROOT / "manual").glob("chapter-*.html"))
    if len(c_pages) != 49:
        errors.append(f"expected 49 command pages, found {len(c_pages)}")
    if len(chapter_pages) != 11:
        errors.append(f"expected 11 chapter pages, found {len(chapter_pages)}")

    index = load_index(errors)
    commands = index.get("commands", [])
    sections = index.get("sections", [])
    meta = index.get("meta", {})
    if meta.get("commandCount") != 49 or len(commands) != 49:
        errors.append(f"index command count mismatch: meta={meta.get('commandCount')} records={len(commands)}")
    if meta.get("chapterCount") != 11:
        errors.append(f"index chapter count mismatch: {meta.get('chapterCount')}")
    if len(sections) != 36:
        errors.append(f"index section count mismatch: {len(sections)}")
    seen_paths: set[str] = set()
    for command in commands:
        path = command.get("path", "")
        if path in seen_paths:
            errors.append(f"duplicate indexed command path {path}")
        seen_paths.add(path)
        if not (ROOT / path).is_file():
            errors.append(f"indexed command points to missing page {path}")
        if not command.get("name") or not command.get("descriptionPlain") or not command.get("risk"):
            errors.append(f"command record is incomplete: {command.get('name')!r}")
        if command.get("risk") not in meta.get("riskLabels", {}):
            errors.append(f"unknown risk key {command.get('risk')!r} for {command.get('name')}")
    for section in sections:
        target = section.get("path", "").split("#", 1)[0]
        if not (ROOT / target).is_file():
            errors.append(f"indexed section points to missing page {section.get('path')}")

    hot = pages[(ROOT / "hot.html").resolve()]
    linked_commands = {
        unquote(urlsplit(href).path).removeprefix("../")
        for tag, href in hot.references
        if tag == "a" and unquote(urlsplit(href).path).startswith("c/")
    }
    for path in seen_paths:
        if path not in linked_commands:
            errors.append(f"hot.html does not link indexed command {path}")

    manual_index = pages[(ROOT / "manual" / "index.html").resolve()]
    linked_chapters = {
        unquote(urlsplit(href).path)
        for tag, href in manual_index.references
        if tag == "a" and "chapter-" in href and href.endswith(".html")
    }
    for path in chapter_pages:
        if path.name not in linked_chapters:
            errors.append(f"manual/index.html does not link {path.name}")

    manifest_path = ROOT / "build-manifest.json"
    if not manifest_path.is_file():
        errors.append("missing build-manifest.json")
    else:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        source = ROOT / "HCS-CPS命令速查手册.md"
        if not source.is_file():
            errors.append("missing source manual")
        else:
            digest = hashlib.sha256(source.read_bytes()).hexdigest()
            if manifest.get("sourceSha256") != digest:
                errors.append("source manual hash does not match build-manifest.json")
        for key, expected in (("commands", 49), ("chapters", 11), ("sections", 36), ("examples", 20)):
            value = manifest.get(key)
            actual = len(value) if isinstance(value, list) else value
            if actual != expected:
                errors.append(f"manifest {key}: expected {expected}, got {actual}")

    if errors:
        print(f"FAILED: {len(errors)} problem(s)")
        for error in errors:
            print(" -", error)
        return 1

    print(
        "OK: "
        f"{len(pages)} HTML pages, {local_references} local references, "
        f"{len(commands)} commands, {len(sections)} searchable manual sections, "
        f"{len(chapter_pages)} chapters, {external_anchor_links} external documentation links"
    )
    print("All generated assets exist; all internal files, links and anchors resolve.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
