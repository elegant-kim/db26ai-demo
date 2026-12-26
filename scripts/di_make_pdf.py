#!/usr/bin/env python3
"""문서 변경 영향도 분석 — 원고를 PDF 로 찍고, 찍은 PDF 에서 글이 온전히 뽑히는지 확인한다.

    ./venv/bin/python scripts/di_make_pdf.py <원고 폴더> <출력 폴더> [--only XS XB@2027-01-04 …] [--latest]

원고 폴더 = `space.toml` + `*.txt`(형식은 `app/di_manuscript.py` 머리말). 문서의 판마다 PDF 하나(`--latest` 면 마지막 판만)와,
출력 폴더에 `manifest.json`(파일 · 문서 코드 · 판 · 쪽 수 · 단위 수 — 올리는 쪽이 파일 이름을 풀지 않게)을 만든다.

찍는 것은 이 Mac 의 헤드리스 Chrome 이다. PDF 에는 글만 든다 — 원고의 표시와 정답은 들지 않는다(`Corpus.html`).
찍은 뒤 앱이 쓰는 것과 같은 pdfplumber 로 다시 뽑아 둘을 본다:
  ① 띄어쓰기가 남았는가 — 글꼴에 따라 공백이 통째로 사라진다(개발노하우 3.4). 공백 비율이 원문의 80% 아래면 실패.
  ② 줄이 빠짐없이 차례대로 뽑혔는가 — 원고의 줄마다(공백을 빼고) PDF 글에서 차례로 찾는다.
하나라도 어긋나면 그 PDF 를 남기지 않고 종료 코드 1.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

CHROME_PATHS = ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Chromium.app/Contents/MacOS/Chromium")
WAIT_SEC = 40                # PDF 하나를 기다리는 한도
SPACE_KEEP = 0.8             # 뽑은 글의 공백 비율이 원문의 이만큼은 돼야 한다


def find_chrome() -> str:
    env = os.environ.get("CHROME")
    for p in (env, *CHROME_PATHS, shutil.which("google-chrome"), shutil.which("chromium"), shutil.which("chromium-browser")):
        if p and Path(p).exists():
            return p
    raise SystemExit("Chrome 을 찾지 못했습니다 — 환경 변수 CHROME 에 실행 파일 경로를 주세요")


def print_pdf(chrome: str, html: str, out: Path, work: Path) -> None:
    """HTML 글을 PDF 로. 프로필은 임시 폴더(쓰고 있는 Chrome 을 건드리지 않는다), 파일 이름은 영문(경로의 한글 · 괄호를 피한다)."""
    src, tmp = work / "page.html", work / "page.pdf"
    src.write_text(html, encoding="utf-8")
    tmp.unlink(missing_ok=True)
    proc = subprocess.Popen([chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check", f"--user-data-dir={work / 'profile'}",
                             "--no-pdf-header-footer", f"--print-to-pdf={tmp}", src.as_uri()], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        end, size = time.time() + WAIT_SEC, -1
        while time.time() < end:
            if proc.poll() is not None and tmp.exists():
                break
            if tmp.exists() and tmp.stat().st_size > 0 and tmp.stat().st_size == size:      # 다 쓰고도 안 끝나는 일이 있다
                break
            size = tmp.stat().st_size if tmp.exists() else -1
            time.sleep(0.4)
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
    if not tmp.exists() or tmp.stat().st_size == 0:
        raise RuntimeError("Chrome 이 PDF 를 만들지 못했습니다")
    shutil.move(str(tmp), str(out))


def extract(pdf: Path) -> tuple[str, int]:
    import pdfplumber
    with pdfplumber.open(str(pdf)) as f:
        pages = [p.extract_text() or "" for p in f.pages]
    return "\n".join(pages), len(pages)


def _squeeze(s: str) -> str:
    return re.sub(r"\s+", "", s)


def space_ratio(s: str) -> float:
    body = s.replace("\n", " ")
    return body.count(" ") / max(len(body), 1)


def check(lines: list[str], source: str, got: str) -> list[str]:
    """뽑은 글이 원고와 맞는가 — 어긋난 것의 목록(없으면 통과)."""
    problems = []
    a, b = space_ratio(source), space_ratio(got)
    if b < a * SPACE_KEEP:
        problems.append(f"띄어쓰기가 사라졌습니다 — 공백 비율 원문 {a:.3f} · 뽑은 글 {b:.3f}(글꼴을 바꿔야 합니다)")
    flat, at, missing = _squeeze(got), 0, []
    for line in lines:
        want = _squeeze(line)
        if not want:
            continue
        k = flat.find(want, at)
        if k < 0:
            missing.append(line)
        else:
            at = k + len(want)
    if missing:
        problems.append(f"뽑은 글에 없는 줄 {len(missing)}개 — 첫 줄: {missing[0][:60]}")
    return problems


def file_name(title: str, version: str) -> str:
    safe = re.sub(r'[\\/:*?"<>|]', " ", title).strip()
    return f"{safe} ({version}).pdf"


def main() -> int:
    from app import di_manuscript as M

    ap = argparse.ArgumentParser(description="원고를 PDF 로 찍고 다시 뽑아 확인한다")
    ap.add_argument("folder", help="원고 폴더(space.toml + *.txt)")
    ap.add_argument("out", help="PDF 를 둘 폴더")
    ap.add_argument("--only", nargs="*", default=[], help="찍을 문서 — 코드 또는 코드@판")
    ap.add_argument("--latest", action="store_true", help="문서마다 마지막 판만")
    args = ap.parse_args()

    try:
        corpus = M.Corpus.load(args.folder)
    except M.ManuscriptError as e:
        print(e, file=sys.stderr)
        return 1
    for w in corpus.warnings:
        print("경고:", w)
    picks = {(x.split("@")[0], x.split("@")[1] if "@" in x else None) for x in args.only}
    docs = []
    for code in sorted(corpus.series):
        versions = corpus.series[code][-1:] if args.latest else corpus.series[code]
        docs += [d for d in versions if not picks or (code, None) in picks or (code, d.version) in picks]
    if not docs:
        print("찍을 문서가 없습니다", file=sys.stderr)
        return 1

    chrome, out = find_chrome(), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    manifest, failed = [], 0
    with tempfile.TemporaryDirectory(prefix="di_pdf_") as work:
        for d in docs:
            name = file_name(d.title, d.version)
            target = out / name
            try:
                print_pdf(chrome, corpus.html(d), target, Path(work))
                got, pages = extract(target)
            except Exception as e:      # 한 문서가 안 찍혀도 나머지는 찍고, 끝에 실패로 알린다
                print(f"✗ {name}: {e}")
                failed += 1
                continue
            lines = [s for _, _, s in corpus.lines(d)]
            problems = check(lines, corpus.text(d), got)
            if problems:
                target.unlink(missing_ok=True)
                failed += 1
                print(f"✗ {name}")
                for p in problems:
                    print("   ", p)
                continue
            manifest.append({"file": name, "code": d.code, "version": d.version, "title": d.title, "kind": d.kind, "pages": pages,
                             "units": len(d.units), "chars": len(corpus.text(d))})
            print(f"✓ {name} — {pages}쪽 · 단위 {len(d.units)}개 · 공백 비율 {space_ratio(got):.3f}(원문 {space_ratio(corpus.text(d)):.3f})")
    if manifest:                                                  # 일부만 다시 찍었으면(`--only`) 나머지 문서의 줄은 그대로 둔다
        at, made = out / "manifest.json", {(r["code"], r["version"]) for r in manifest}
        kept = [r for r in json.loads(at.read_text(encoding="utf-8")) if (r["code"], r["version"]) not in made and (out / r["file"]).is_file()] if at.is_file() else []
        at.write_text(json.dumps(sorted(kept + manifest, key=lambda r: (r["code"], r["version"])), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"PDF {len(manifest)}개" + (f" · 실패 {failed}개" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
