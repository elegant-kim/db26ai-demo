# 문서 변경 영향도 분석 — 표본 원고

`app/di_sample.py` 의 표본 묶음과 **같은 내용**을 원고로 적은 것이다. 외부 문서 넷(「…(예시)」), 내부 문서 일곱, 개정 셋.
**전부 지어낸 것이다** — 실제 규범의 이름, 조 번호, 문장을 옮기지 않았다.

원고는 글과 정답을 한 파일에 같이 적는다. 표시(`{{…}}`, `@…`)를 걷어 내면 PDF 로 찍을 글이 되고, 표시만 모으면 정답 관계가 된다.
형식의 정본은 `app/di_manuscript.py` 의 머리말이다.

| 파일 | 무엇 |
|---|---|
| `space.toml` | 묶음 설정 — 회사의 인가 범위, 범위와 서로소, 조직과 역할, 주제, 문서 종류별 승인 기구 |
| `XD.txt` · `XR.txt` | 외부: 시행령(예시), 감독규정(예시) |
| `XS@1.txt` · `XS@2.txt` · `XS@3.txt` | 외부: 협회 표준기준(예시)의 세 판 — 둘째, 셋째가 개정판이다 |
| `XB@1.txt` · `XB@2.txt` | 외부: 협회 업무규정(예시)의 두 판 |
| `R01.txt` · `G02.txt` · `G03.txt` · `G09.txt` | 내부: 내부통제기준, 지침 셋 |
| `M01.txt` · `M02.txt` · `F04.txt` | 내부: 매뉴얼 둘(번호가 `12.1` 꼴), 서식 하나 |

파일 이름은 자유다(문서 코드와 판은 머리말에서 읽는다). 한 파일이 한 문서의 한 판이다.

```bash
# 원고가 내는 정답이 손으로 적은 표본과 같은지, 원고의 잘못을 잡는지 (DB 없이)
./venv/bin/python -m pytest tests/test_di_manuscript.py -q

# PDF 로 찍고, 찍은 PDF 에서 글이 온전히 뽑히는지 확인 (이 Mac 의 Chrome)
./venv/bin/python scripts/di_make_pdf.py sql/seed/doc_impact_sample /tmp/di_sample_pdf
```

표본을 고칠 때는 `app/di_sample.py` 와 이 원고를 **같이** 고친다 — 한쪽만 고치면 `tests/test_di_manuscript.py` 가 떨어진다.
`app/di_sample.py` 를 고치면 「DB 에서 확인한 판」 의 지문도 바뀐다(`tests/test_di_units.py` 의 `VERIFIED_IN_DB`).
