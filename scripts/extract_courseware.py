#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从本地课件目录批量抽取 .pptx / .pdf 的文字，按页输出 txt 和 manifest.json。

用法：
  python extract_courseware.py "C:\\Users\\...\\Desktop\\课程课件" --out "<workspace>\\courseware"

说明：
- .pptx 用标准库直接读 OOXML（含表格、组合形状、SmartArt、备注页文字）。
- .pdf 优先用 PyMuPDF (fitz)，没有则尝试 pypdf。
- 旧版 .ppt 不解析，只提示先另存为 .pptx/.pdf；不要把纯文字抽取当成公式/图表的完整还原。
"""
import argparse
import json
import posixpath
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

A_P = "{http://schemas.openxmlformats.org/drawingml/2006/main}p"
A_T = "{http://schemas.openxmlformats.org/drawingml/2006/main}t"
REL_NS = "{http://schemas.openxmlformats.org/package/2006/relationships}"


def paragraphs_from_xml(xml_bytes):
    root = ET.fromstring(xml_bytes)
    out = []
    last = None
    for p in root.iter(A_P):
        txt = "".join((t.text or "") for t in p.iter(A_T)).strip()
        if not txt or txt == last:
            continue
        out.append(txt)
        last = txt
    return out


def rels_for_slide(z, names, num):
    rel_name = f"ppt/slides/_rels/slide{num}.xml.rels"
    if rel_name not in names:
        return []
    try:
        root = ET.fromstring(z.read(rel_name))
    except Exception:
        return []
    targets = []
    for rel in root.iter(REL_NS + "Relationship"):
        target = rel.get("Target", "")
        if not target:
            continue
        full = posixpath.normpath(posixpath.join("ppt/slides", target))
        targets.append(full)
    return targets


def extract_pptx(path):
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())

        def read_xml(name_):
            return paragraphs_from_xml(z.read(name_))

        slide_names = sorted(
            [n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)],
            key=lambda n: int(re.findall(r"\d+", n)[0]),
        )
        pages = []
        for sn in slide_names:
            num = int(re.findall(r"\d+", sn)[0])
            paras = read_xml(sn)
            seen = set(paras)
            for target in rels_for_slide(z, names, num):
                if target not in names:
                    continue
                base = posixpath.basename(target)
                if "notesSlide" in base or target.startswith("ppt/diagrams/") or target.startswith("ppt/charts/"):
                    for t in read_xml(target):
                        if t not in seen:
                            seen.add(t)
                            paras.append(t)
            pages.append({"page": len(pages) + 1, "slide": num, "paras": paras})
        return pages


def extract_pdf(path):
    try:
        import fitz  # type: ignore

        doc = fitz.open(str(path))
        pages = []
        for i, page in enumerate(doc, 1):
            pages.append({"page": i, "text": page.get_text("text").strip()})
        doc.close()
        return pages
    except ImportError:
        pass
    except Exception as exc:
        raise RuntimeError(f"PyMuPDF 读取失败：{exc!r}")

    try:
        from pypdf import PdfReader  # type: ignore

        reader = PdfReader(str(path))
        pages = []
        for i, page in enumerate(reader.pages, 1):
            try:
                txt = (page.extract_text() or "").strip()
            except Exception:
                txt = ""
            pages.append({"page": i, "text": txt})
        return pages
    except ImportError as exc:
        raise RuntimeError(
            "缺少 PDF 解析库：请先 pip install pymupdf（或 pypdf），或直接让 Read 工具查看 PDF 页。"
        ) from exc


def format_pptx(name, pages):
    lines = [f"===== 课件：{name}（共 {len(pages)} 张）=====", ""]
    for p in pages:
        lines.append(f"--- 第 {p['page']} 张（slide{p['slide']}）---")
        if p["paras"]:
            lines.extend(p["paras"])
        else:
            lines.append("[本页几乎无可抽取文字，可能是纯图/公式页，请渲染后查看]")
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def format_pdf(name, pages):
    lines = [f"===== 课件：{name}（共 {len(pages)} 页）=====", ""]
    for p in pages:
        lines.append(f"--- 第 {p['page']} 页 ---")
        txt = p["text"]
        if len(txt) < 20:
            lines.append("[本页文字很少，可能是扫描件、公式或图表，请直接查看原 PDF 页]")
        if txt:
            lines.append(txt)
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def say(msg):
    """stdout 被管道提前关闭（如 | Select-Object -First N）时不抛栈。"""
    try:
        print(msg, flush=True)
    except OSError:
        pass


def main():
    parser = argparse.ArgumentParser(description="抽取课程课件文字")
    parser.add_argument("input_dir", help="课件目录，包含 .pptx / .pdf")
    parser.add_argument("--out", default="", help="输出目录；默认 <input_dir>\\_extracted_text")
    args = parser.parse_args()

    src = Path(args.input_dir).expanduser().resolve()
    if not src.is_dir():
        raise SystemExit(f"课件目录不存在：{src}")
    out = Path(args.out).expanduser().resolve() if args.out else (src / "_extracted_text")
    out.mkdir(parents=True, exist_ok=True)

    files = sorted(
        [p for p in src.iterdir() if p.is_file() and p.suffix.lower() not in (".tmp", ".lnk")],
        key=lambda p: p.name.lower(),
    )
    manifest = []
    idx = 0
    for fp in files:
        suffix = fp.suffix.lower()
        if suffix not in (".ppt", ".pptx", ".pdf"):
            continue
        idx += 1
        info = {
            "idx": idx,
            "name": fp.name,
            "type": suffix.lstrip("."),
            "size": fp.stat().st_size,
            "ok": False,
            "pages": 0,
            "chars": 0,
            "outfile": "",
            "error": "",
        }
        if suffix == ".ppt":
            info["error"] = "旧版 .ppt：请先用 PowerPoint/LibreOffice 另存为 .pptx 或 .pdf"
            manifest.append(info)
            say(f"SKIP  {fp.name} :: {info['error']}")
            continue
        try:
            if suffix == ".pptx":
                pages = extract_pptx(fp)
                body = format_pptx(fp.name, pages)
            else:
                pages = extract_pdf(fp)
                body = format_pdf(fp.name, pages)
            text_file = out / f"{idx:02d}_{fp.stem}.txt"
            text_file.write_text(body, encoding="utf-8")
            info.update(
                ok=True,
                pages=len(pages),
                chars=len(body),
                outfile=str(text_file),
            )
            say(f"OK    {fp.name} ({len(pages)} 页, {len(body)} 字) -> {text_file.name}")
        except Exception as exc:
            info["error"] = repr(exc)
            say(f"ERROR {fp.name} :: {exc}")
        manifest.append(info)

    if idx == 0:
        say("未找到 .ppt/.pptx/.pdf 课件文件。")
    manifest_path = out / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    say(f"manifest: {manifest_path}")


if __name__ == "__main__":
    main()
