#!/usr/bin/env python3
"""校验章节/分段背诵版 HTML（选项 5）的“老师原话”是否可核对、字段是否完整。

用法：
  python verify_recitation_html.py "<背诵版.html>" --transcript "<逐字稿1.md>" [--transcript "<逐字稿2.md>" ...]

校验内容：
  1. 每张 .item 背诵卡必须有 data-src / data-time / data-quote、.badge、.title、.body 答案；
  2. 可见的 .quote 老师原话必须与 data-quote 一致；
  3. 给了 --transcript 时，data-quote 的每个片段（可用……省略语气词）必须能在
     data-src 对应的逐字稿中逐字找到（忽略标点与空白）；
  4. 必背卡不能标“不考/了解/待核对”等非必背标签。

注意：脚本无法判断“老师刚说完重点后，下一段内容是否被误收为同一重点”——
指代对象与过渡边界仍需按 references/recitation-html.md 人工复核。
"""

from __future__ import annotations

import argparse
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link",
    "meta", "param", "source", "track", "wbr",
}
BAD_BADGES = re.compile(r"不考|不用|了解|待核对|非重点|不背")
GOOD_BADGE = re.compile(r"必记|必背|必考|会考|要考|重点|掌握|记住")
TIME_RE = re.compile(r"^\d{1,2}:\d{2}(?::\d{2})?$")
NORM_RE = re.compile(
    r"[\s\u3000，。；、：！？、“”‘’「」『』（）()【】\[\]{}<>《》〈〉—\-–…\.!,;:?~/\\|*#_`'\"·]+"
)
SPEAKER_RE = re.compile(
    r"^\s*\*\*\[\d{1,2}:\d{2}(?::\d{2})?\]\s*[^*\n]{0,20}\*\*\s*", re.M
)


def normalize(text: str) -> str:
    return NORM_RE.sub("", text or "").lower()


class RecitationParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[dict] = []
        self.items: list[dict] = []
        self.current: dict | None = None
        self.item_depth: int | None = None
        self.ids: set[str] = set()

    def _active_classes(self) -> set[str]:
        classes: set[str] = set()
        for entry in self.stack:
            classes.update(entry.get("classes", []))
        return classes

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        ad = {k: (v or "") for k, v in attrs}
        classes = ad.get("class", "").split()
        if ad.get("id"):
            self.ids.add(ad["id"])
        if tag not in VOID_TAGS:
            self.stack.append({"tag": tag, "classes": classes})

        if tag == "div" and "item" in classes and self.current is None:
            self.current = {
                "attrs": ad,
                "badge": "",
                "quote": "",
                "title": "",
                "body": "",
                "gloss": "",
                "strong": 0,
            }
            self.item_depth = len(self.stack)

        if self.current is not None and tag in ("strong", "b"):
            self.current["strong"] += 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS:
            self.handle_endtag(tag)

    def handle_data(self, data: str) -> None:
        if self.current is None:
            return
        classes = self._active_classes()
        if "badge" in classes:
            self.current["badge"] += data
        elif "quote" in classes:
            self.current["quote"] += data
        elif "title" in classes:
            self.current["title"] += data
        elif "gloss" in classes:
            self.current["gloss"] += data
        elif "body" in classes:
            self.current["body"] += data

    def handle_endtag(self, tag: str) -> None:
        if not self.stack:
            return
        idx = len(self.stack) - 1
        while idx >= 0 and self.stack[idx]["tag"] != tag:
            idx -= 1
        if idx < 0:
            return
        popped_depth = idx + 1
        del self.stack[idx:]
        if self.current is not None and self.item_depth == popped_depth:
            self.items.append(self.current)
            self.current = None
            self.item_depth = None


def load_transcripts(paths: list[str]) -> list[tuple[Path, str]]:
    loaded: list[tuple[Path, str]] = []
    for raw in paths:
        path = Path(raw)
        if not path.is_file():
            print(f"WARN 逐字稿不存在，已跳过：{path}")
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        text = SPEAKER_RE.sub("", text)
        loaded.append((path, normalize(text)))
    return loaded


def split_quote_fragments(quote: str) -> list[str]:
    parts = re.split(r"……|…|\.{3,}", quote)
    return [normalize(p) for p in parts if normalize(p)]


def main() -> int:
    parser = argparse.ArgumentParser(description="校验背诵版 HTML 的老师原话与字段完整性")
    parser.add_argument("html_file", help="背诵版 HTML 路径")
    parser.add_argument(
        "--transcript",
        action="append",
        default=[],
        help="该组对应的课堂逐字稿 Markdown，可重复传多个",
    )
    args = parser.parse_args()

    html_path = Path(args.html_file)
    if not html_path.is_file():
        print(f"ERROR 找不到 HTML 文件：{html_path}")
        return 1
    raw_html = html_path.read_text(encoding="utf-8", errors="replace")

    parser_obj = RecitationParser()
    parser_obj.feed(raw_html)
    parser_obj.close()

    errors: list[str] = []
    warnings: list[str] = []
    transcripts = load_transcripts(args.transcript)

    if not parser_obj.items:
        errors.append("未找到任何 .item 背诵卡（每张必背卡必须使用 class=\"item\"）")
    if re.search(r"auth_key|jwt_token", raw_html, re.I):
        errors.append("HTML 中发现 auth_key / jwt_token，禁止写入交付物")
    for button_id in ("btnMaskAll", "btnKeyOnly", "btnShowAll"):
        if button_id not in parser_obj.ids:
            warnings.append(f"未找到自测按钮 id={button_id}（请确认保留了模板自测条）")

    for i, item in enumerate(parser_obj.items, 1):
        attrs = item["attrs"]
        title = re.sub(r"\s+", " ", item["title"]).strip() or f"第 {i} 张卡片"
        tag = f"第 {i} 张卡片「{title[:36]}」"

        data_src = (attrs.get("data-src") or "").strip()
        data_time = (attrs.get("data-time") or "").strip()
        data_quote = (attrs.get("data-quote") or "").strip()
        visible_quote = re.sub(r"\s+", " ", item["quote"]).strip()
        badge = re.sub(r"\s+", " ", item["badge"]).strip()
        body_text = re.sub(r"\s+", " ", item["body"]).strip()

        if not title:
            errors.append(f"{tag} 缺少 .title 知识点标题")
        if not body_text:
            errors.append(f"{tag} 缺少 .body 下的背诵答案 <p>")
        else:
            # .body 包含序号，排除只有序号的情况
            if len(normalize(body_text)) < 4:
                errors.append(f"{tag} 的背诵答案过短或为空")
        if not badge:
            errors.append(f"{tag} 缺少 .badge 掌握级别（如 必记 / 要掌握）")
        elif BAD_BADGES.search(badge):
            errors.append(f"{tag} 的 .badge=“{badge}” 属于不考/了解/待核对，不能放进必背卡")
        elif not GOOD_BADGE.search(badge):
            errors.append(f"{tag} 的 .badge=“{badge}” 未包含明确掌握级别（必记/掌握/会考/重点等）")

        if not data_src:
            errors.append(f"{tag} 缺少 data-src（对应逐字稿标识，如 2026-11-01_第3节）")
        if not data_time or not TIME_RE.match(data_time):
            errors.append(f"{tag} 缺少合法 data-time（格式 mm:ss 或 h:mm:ss）")
        if not data_quote:
            errors.append(f"{tag} 缺少 data-quote（老师原话逐字文本）")
        elif len(normalize(data_quote)) < 6:
            errors.append(f"{tag} 的 data-quote 太短（<6 个有效字符），无法核对")
        if not visible_quote:
            errors.append(f"{tag} 缺少可见的 .quote 老师原话")
        elif data_quote and normalize(visible_quote) != normalize(data_quote):
            errors.append(f"{tag} 可见老师原话与 data-quote 不一致，请保持逐字一致")

        if transcripts and data_quote and data_src:
            candidates = [
                (path, text)
                for path, text in transcripts
                if data_src in path.name or data_src in path.stem
            ]
            if not candidates:
                errors.append(
                    f"{tag} 的 data-src=“{data_src}” 没有匹配到任何 --transcript 文件名"
                )
            else:
                fragments = split_quote_fragments(data_quote)
                found_any = False
                for path, text in candidates:
                    missing = [frag for frag in fragments if frag not in text]
                    if not missing:
                        found_any = True
                        break
                if not found_any:
                    sample = fragments[0][:24] if fragments else data_quote[:24]
                    errors.append(
                        f"{tag} 的老师原话在 data-src=“{data_src}” 对应逐字稿中未逐字找到"
                        f"（首段：{sample}…）；请核对原话或移出必背卡"
                    )

    mode = "含逐字稿逐字核对" if transcripts else "仅结构检查（未传 --transcript）"
    print(f"== 背诵版 HTML 校验：{html_path.name}（{mode}）==")
    print(f"卡片数：{len(parser_obj.items)}；逐字稿数：{len(transcripts)}")
    for w in warnings:
        print(f"WARN  {w}")
    for e in errors:
        print(f"ERROR {e}")
    if errors:
        print(f"结果：未通过（{len(errors)} 个错误，{len(warnings)} 个提醒）")
        print("提醒：脚本只能核对字段和原话存在性；指代对象与过渡边界仍需按 references/recitation-html.md 人工复核。")
        return 1
    print(f"结果：通过（0 个错误，{len(warnings)} 个提醒）")
    print("提醒：脚本通过不等于重点归属一定正确；请完成人工复核（重点句后是否跨过过渡语到下个话题）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
