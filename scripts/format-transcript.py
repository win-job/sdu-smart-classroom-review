#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 lark-cli note +transcript 导出的逐字稿整理成带课程信息与统一时间戳的 Markdown。

用法示例：
  python format-transcript.py --input notes/123/unified_transcript.md \
      --output "《课程名》_2026-12-18_课堂逐字稿.md" \
      --course "课程名" --session "第3节" --teacher "某老师" \
      --class-time "2026-12-18 11:10-12:00" --duration "52:01"
"""
import argparse
import re
from pathlib import Path

SPEAKER_RE = re.compile(r"@\s*(说话人\s*\d+)\s+(\d{1,2}:\d{2}(?::\d{2})?)")
BRACKET_SPEAKER_RE = re.compile(
    r"^(\d{1,2}:\d{2}(?::\d{2})?)\s+(说话人\s*\d+)\s*$", re.MULTILINE
)


def normalize(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\u200b", "").replace("\ufeff", "")
    text = SPEAKER_RE.sub(r"**[\2] \1**", text)
    text = BRACKET_SPEAKER_RE.sub(r"**[\1] \2**", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def build_header(args) -> str:
    title = args.title or f"《{args.course}》{args.session} 课堂逐字稿"
    lines = [f"# {title}", ""]
    meta = [
        ("课程", args.course),
        ("节次", args.session),
        ("教师", args.teacher),
        ("上课时间", args.class_time),
        ("视频时长", args.duration),
        ("来源", args.source),
    ]
    for key, value in meta:
        if value:
            lines.append(f"- **{key}**：{value}")
    lines.append(
        "- **说明**：文字由课堂视频音轨自动转写而成，保留了时间戳和说话人标记"
        "（通常“说话人 1”为授课教师）。语音识别对个别专业名词、人名可能出现同音误写，"
        "复习时请以教材、课堂课件和老师板书为准。"
    )
    lines.extend(["", "---", ""])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="整理课堂逐字稿 Markdown")
    parser.add_argument("--input", required=True, help="原始逐字稿 Markdown 路径")
    parser.add_argument("--output", required=True, help="输出 Markdown 路径")
    parser.add_argument("--title", default="", help="可选标题；默认《课程》节次 课堂逐字稿")
    parser.add_argument("--course", default="", help="课程名称")
    parser.add_argument("--session", default="", help="第几节，如 第3节 或 第 3 节")
    parser.add_argument("--teacher", default="", help="教师")
    parser.add_argument("--class-time", default="", help="上课时间，如 2026-12-18 11:10-12:00")
    parser.add_argument("--duration", default="", help="视频时长，如 52:01")
    parser.add_argument("--source", default="", help="来源说明；默认由 --classroom 开关决定")
    parser.add_argument("--no-header", action="store_true", help="只规整时间戳，不加头信息")
    args = parser.parse_args()

    src = Path(args.input)
    dst = Path(args.output)
    if not src.exists():
        raise SystemExit(f"输入文件不存在：{src}")
    raw = src.read_text(encoding="utf-8", errors="replace")
    body = normalize(raw)
    if not body:
        raise SystemExit("输入逐字稿为空，未写出文件。")

    if args.no_header:
        content = body + "\n"
    else:
        if not args.course and not args.session:
            raise SystemExit("请至少提供 --course 与 --session，或使用 --no-header。")
        args.source = args.source or "山东大学（威海）智慧教室课程回放"
        content = build_header(args) + "\n" + body + "\n"

    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(content, encoding="utf-8")
    print(f"written: {dst.resolve()} ({len(content)} chars)")


if __name__ == "__main__":
    main()
