#!/usr/bin/env python
"""문서 변경 영향도 분석 — 규칙으로 뽑은 것을 원고의 정답과 견준다 (설계 docs/design/10 6.4).

    ./venv/bin/python scripts/di_extract_check.py <원고 폴더> [--pdf <PDF 폴더>] [-v 항목 …]

  원고 폴더   `app/di_manuscript.py` 형식의 원고와 space.toml (표본: sql/seed/doc_impact_sample)
  --pdf       `scripts/di_make_pdf.py` 가 찍은 PDF 폴더(manifest.json). 주면 앱과 같은 길(pdfplumber)로 읽어 뽑고, 안 주면 원고가 내는 글에서 뽑는다
  -v 항목     빠진 것 · 더 뽑힌 것 · 속성이 다른 것을 줄줄이 적는다: units links defs adopts uses reqs req_links mentions

표의 읽는 법은 `app/di_extract.py` 의 머리말. 종류마다 「정답에 있는 것 가운데 찾은 것」(재현)과 「내부 문서에서 뽑은 것 가운데 정답에 있는 것」(정밀)이다.
DB · LLM 을 쓰지 않는다. 종료 코드: 조문 단위가 정답과 하나라도 다르면 1(나누기가 틀리면 그 뒤의 것은 모두 어긋난다).
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import di_extract as X  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="규칙으로 뽑은 것을 원고의 정답과 견준다")
    ap.add_argument("folder", help="원고 폴더")
    ap.add_argument("--pdf", help="PDF 폴더(manifest.json 이 있는 곳)")
    ap.add_argument("-v", nargs="*", default=[], metavar="항목", help="줄줄이 적을 항목")
    args = ap.parse_args()
    started = time.time()
    tallies, got, _lib, corpus = X.check_corpus(args.folder, args.pdf)
    print(f"문서 {len(corpus.series)}건 · 판 {len(got)}개 · {'PDF 에서' if args.pdf else '원고의 글에서'} · {time.time() - started:.1f}초")
    print(X.report(tallies))
    for key in args.v:
        t = tallies.get(key)
        if t is None:
            print(f"모르는 항목: {key} — {' '.join(X.LABELS)}")
            continue
        print(f"--- {X.LABELS[key]}: 빠짐 {len(t.missed)} · 더 뽑힘 {len(t.extra)} · 속성이 다름 {len(t.differ)}")
        for tag, k in t.missed:
            print("  빠짐", tag, k)
        for tag, k in t.extra:
            print("  더  ", tag, k)
        for row in t.differ:
            print("  다름", *row)
    units = tallies["units"]
    return 0 if units.truth == units.same == units.got else 1


if __name__ == "__main__":
    sys.exit(main())
