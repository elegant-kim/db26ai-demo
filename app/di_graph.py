"""⑦ 라이브 데모 › 문서 변경 영향도 분석 — 그래프 층: 만들기 · 추론 · 묶음 · 상태 · 질의 · 근거 (설계 `docs/design/10` 4.1 · 5.4 · 부록 B).

한 문서 묶음(`Space`) = 온톨로지 그래프 1 + 층 그래프 5(구조 · 관계(규칙) · 관계(LLM) · 속성 · 변경) + 추론 그래프 1(OWL2RL, 근거 포함) + 묶음 이름 1.
  · 온톨로지 그래프는 **묶음마다 한 벌**이다(어휘의 정본은 코드 `di_onto.tbox()` 하나) — 한 묶음을 다시 만들거나 어휘를 고쳐도 다른 묶음의 추론이 낡지 않는다.
  · 추론에는 온톨로지 + 구조 + 관계 둘만 넣는다. 속성 · 변경은 추론 밖이고, 질의는 묶음 이름(`…_ALL`)으로 여섯 그래프와 추론을 한 번에 묻는다.
  · 변경 · 속성 층은 통째로 바꾼다(`replace_layer`) — 추론을 다시 하지 않는다. 개정판을 올려 영향을 볼 때 하는 일이 이것이다.
    지우고 넣기를 한 트랜잭션의 DML 로 한다: 읽는 쪽은 옛 것 아니면 새 것만 보고, 그래프를 비우는 DDL 과 달리 질의의 커서를 무효로 만들지 않는다.
  · **동기화(`sync`)** 는 그래프에 지금 든 사실을 읽어 원하는 사실과 비교하고 가장 싼 길을 고른다 — 그대로면 아무것도 안 하고, 변경 · 속성 층만 다르면
    그 층만 갈아 끼우고, 더할 것만 있으면 증분 추론, 추론에 든 사실이 없어지거나 어휘가 바뀌었을 때만 처음부터 만든다. 끊긴 뒤에 다시 불러도 된다.
  · 그래프 이름은 이 파일이 만든 것만 쓴다(화면이 넘기지 못한다). SPARQL 문장은 리터럴로 조립한다(`app/rdf.py` 의 규칙 — bind 로 못 넘긴다).
  · 만들기 · 지우기 · 층 바꾸기는 풀 밖 단독 커넥션으로 돌리고 단계마다 알린다. 읽는 함수는 커넥션을 받는다.
  · **추론은 두 번에 나눠 한다** — 어휘만 넣고 한 번(이때 추론 그래프가 생긴다), 사실을 다 넣고 한 번(더한 만큼만, `INC=T`). 다 넣고 한 번에
    추론하면 규모(트리플 2만 7천 건)에서 23~24분이 걸렸고 이렇게 나누면 2분 30초다. 결과는 같다(설계 3.4 의 ①).
  · 추론을 부른 접속이 끊겨도 DB 의 추론은 끝까지 돈다 — 다시 붙어 끝나기를 기다렸다가 이어 간다(`_infer`). 프로세스째 죽었으면 `finish` 가
    남은 단계를 한다. 도는 동안 추론의 상태는 `FAILED` 로 보여서(끝나야 `VALID`) 도는지는 `v$sql` 로 가린다.
  · 만든 뒤에는 그래프와 추론의 옵티마이저 통계를 모은다 — 통계가 없는 채로는 규모에서 조인이 많은 질의가 끝나지 않았다(설계 3.4).
  · 경로(`+` · `*`)는 한도 없이 따라가게 묻는다(`ALL_MAX_PP_DEPTH(0)`). 옵션을 안 주면 열 걸음에서 **말없이 잘린다**.
  · 한 단계 관계(`edges`)와 근거(`load_proofs`)는 SPARQL 이 아니라 뷰를 SQL 로 읽는다 — DB 의 Java 가 멈춘 때에도 읽힌다.
RDF 네트워크는 Graph › RDF 와 같은 것(`rdf.NET`)을 쓴다. 스키마 이름은 적지 않는다.
"""
from __future__ import annotations

import asyncio
import logging
import re
import time
from dataclasses import dataclass

from app import di_onto as O
from app import rdf
from app.database import connect_standalone
from app.rdf import NET, VALUES, _first, _owner, _rows, sql_literal

logger = logging.getLogger(__name__)

RULEBASE = "OWL2RL"                     # 속성 사슬은 OWL2RL 에서만 된다. 사용자 규칙은 쓰지 않는다(근거를 못 쓰게 된다)
INFER_OPTIONS = "INC=T,PROOF=T"         # 다음부터는 더한 만큼만 · 근거를 남긴다
# 경로의 깊이 한도 — 옵션을 안 주면 열 걸음까지만 따라가고 더 먼 것이 **말없이** 빠진다. 그래서 기본은 0 = 한도 없음(CONNECT BY)이다.
# 한도 없음은 틀리지 않지만 서로 인용이 촘촘한 묶음에서는 느리다 — 단위 1,300개의 묶음에서 영향 질의 하나가 21초였다. 그래프에서 잰 깊이
# (`di_paths.path_depth` — 가장 먼 두 노드 사이의 걸음 수)를 `depth` 로 주면 그 걸음 수까지 조인을 펼친 SQL 이 되어 같은 답이 0.1초에 나온다.
# 하나 적게 주면 가장 먼 노드가 빠진다 — 재지 않은 값은 주지 않는다(설계 3.4)
MATCH_OPTIONS = " ALL_MAX_PP_DEPTH(0) "
MAX_DEPTH = 60                          # 이보다 깊으면 펼친 문장이 커진다(48단에서 새 문장의 풀이 2.4초 · 다시 0.25초) — 한도 없음으로 묻는다
INSERT_BATCH = 2000
BULK_ROWS = 5000                        # 줄이 많은 질의에서 한 번에 받는 줄 수 — 기본(100)이면 3만 줄에 왕복이 300번이다(규모에서 2.8초 → 0.4초)
# 호출 하나의 제한(60분). 나눠 하는 추론은 규모에서도 호출 하나가 2분 남짓이다. 넉넉히 둔 것은 끝나지 못한 추론을 지우고 다시 할 때(`finish`)
# 그 추론이 「다 들어 있는 그래프의 전체 추론」 이라서다 — 규모에서 23~25분이었다(1,386 · 1,425 · 1,478초)
BUILD_TIMEOUT_MS = 3_600_000
KEEPALIVE_MIN = 1                       # 추론처럼 몇 분씩 도는 호출 — 오가는 것이 없는 접속을 중간 장비가 끊지 않게
WAIT_STEP_S = 5                         # 끊긴 추론이 끝나기를 기다리며 다시 보는 간격
# 접속이 끊겨서 난 오류 — 호출은 DB 에서 계속 돌 수 있다
_LOST = ("DPY-4011", "DPY-6005", "DPY-6000", "DPY-1001", "ORA-03113", "ORA-03114", "ORA-03135", "ORA-12170", "ORA-12541", "ORA-12547")
INDEX_STATUSES = ("INCOMPLETE", "INVALID")
GRAPH_LAYERS = ("ONTO", *O.LAYERS)


class DiError(Exception):
    """화면에 그대로 보여 줄 오류."""


_PREFIX = re.compile(r"^(DI|PYTEST)_[A-Z0-9]{1,12}$")
_SPACE_KEY = re.compile(r"^[a-z][a-z0-9_]{0,30}$")


@dataclass(frozen=True)
class Space:
    """문서 묶음 하나. key = 자료 이름 공간의 끝 이름, prefix = 그래프 이름의 머리."""
    key: str
    prefix: str
    label: str
    test: bool = False

    def __post_init__(self):
        if not _SPACE_KEY.match(self.key):
            raise DiError(f"묶음 키는 영문 소문자로 시작하는 영문 · 숫자 · 밑줄입니다: {self.key!r}")
        if not _PREFIX.match(self.prefix):
            raise DiError(f"그래프 이름의 머리는 DI_<코드> 꼴입니다: {self.prefix!r}")
        if self.test != self.prefix.startswith("PYTEST_"):
            raise DiError("테스트 묶음의 그래프 이름은 PYTEST_ 로, 그 밖의 묶음은 DI_ 로 시작합니다.")

    @property
    def ns(self) -> str:
        return O.data_ns(self.key)

    def graph(self, layer: str) -> str:
        if layer not in GRAPH_LAYERS:
            raise DiError(f"모르는 층입니다: {layer}")
        return f"{self.prefix}_{layer}"

    @property
    def inf(self) -> str:
        return f"{self.prefix}_INF"

    @property
    def coll(self) -> str:
        return f"{self.prefix}_ALL"

    @property
    def infer_graphs(self) -> list[str]:
        return [self.graph(k) for k in ("ONTO", *O.INFER_LAYERS)]

    @property
    def all_graphs(self) -> list[str]:
        return [self.graph(k) for k in GRAPH_LAYERS]

    def iri(self, key: str) -> str:
        """자료의 이름 → `<IRI>` — 질의에는 언제나 온전한 IRI 를 넣는다."""
        return f"<{self.ns}{key}>"


def make_space(key: str, code: str, label: str) -> Space:
    """시연용 묶음 — 그래프 이름은 `DI_<코드>_…`."""
    return Space(key, f"DI_{code.upper()}", label)


# 통합 테스트 전용 — 테스트는 이 이름의 그래프만 만들고 지운다(Mac 과 운영이 같은 DB)
TEST_SPACE = Space("pytest", "PYTEST_DI", "테스트", test=True)


# ── 문장 ─────────────────────────────────────────────────────────────────────
def _args(owner: str) -> str:
    return f"network_owner => '{owner}', network_name => '{NET}'"


def _models(names: list[str]) -> str:
    return ", ".join(f"'{n}'" for n in names)


def statements(sp: Space, owner: str = "<스키마>") -> dict[str, str]:
    """만드는 문장 — build 가 실제로 실행하는 글(화면에도 이것을 보인다). `{graph}` 는 그래프마다 채운다."""
    a = _args(owner)
    return {
        "network": f"BEGIN SEM_APIS.CREATE_RDF_NETWORK('{rdf.TABLESPACE}', {a}); END;",
        "graph": "BEGIN SEM_APIS.CREATE_RDF_GRAPH('{graph}', NULL, NULL, " + a + "); END;",
        "insert": "INSERT INTO \"" + NET + "#RDFT_{graph}\" (triple)\nVALUES (SDO_RDF_TRIPLE_S('{graph}', :s, :p, :o, '" + owner + "', '" + NET + "'))",
        "clear": "DELETE FROM \"" + NET + "#RDFT_{graph}\"",
        "infer": (f"BEGIN SEM_APIS.CREATE_INFERRED_GRAPH('{sp.inf}',\n  SEM_MODELS({_models(sp.infer_graphs)}),\n"
                  f"  SEM_RULEBASES('{RULEBASE}'), options => '{INFER_OPTIONS}', {a}); END;"),
        "collection": (f"BEGIN SEM_APIS.CREATE_RDF_GRAPH_COLLECTION('{sp.coll}',\n  rdf_graphs => SEM_MODELS({_models(sp.all_graphs)}),\n"
                       f"  inferred_graphs => SEM_ENTAILMENTS('{sp.inf}'), {a}); END;"),
        "stats": ("BEGIN\n" + "".join(f"  SEM_APIS.ANALYZE_RDF_GRAPH('{g}', {a});\n" for g in sp.all_graphs)
                  + f"  SEM_APIS.ANALYZE_INFERRED_GRAPH('{sp.inf}', {a});\nEND;"),
        "stats_graph": "BEGIN SEM_APIS.ANALYZE_RDF_GRAPH('{graph}', " + a + "); END;",
        "drop_collection": f"BEGIN SEM_APIS.DROP_RDF_GRAPH_COLLECTION('{sp.coll}', {a}); END;",
        "drop_infer": f"BEGIN SEM_APIS.DROP_INFERRED_GRAPH('{sp.inf}', {a}); END;",
        "drop_graph": "BEGIN SEM_APIS.DROP_RDF_GRAPH('{graph}', " + a + "); END;",
    }


def _view(kind: str, name: str) -> str:
    return f'"{NET}#{kind}_{name}"'


# ── 지금 있는 것 ─────────────────────────────────────────────────────────────
async def _existing(conn, sp: Space) -> dict:
    """그 묶음의 이름으로 지금 있는 것 — 그래프(이름 → 번호) · 추론(상태, 없으면 None) · 묶음."""
    _, rows = await _rows(conn, "SELECT COUNT(*) FROM user_tables WHERE table_name = :t", {"t": f"{NET}#RDF_VALUE$"})
    out = {"network": rows[0][0] > 0, "graphs": {}, "inferred": None, "collection": False}
    if not out["network"]:
        return out
    names = sp.all_graphs
    binds = {f"g{k}": n for k, n in enumerate(names)}
    _, rows = await _rows(conn, f'SELECT model_name, model_id FROM "{NET}#RDF_MODEL$" WHERE model_name IN ({", ".join(":" + b for b in binds)})', binds)
    out["graphs"] = {r[0]: int(r[1]) for r in rows}
    _, rows = await _rows(conn, f'SELECT status FROM "{NET}#RDF_RULES_INDEX_INFO" WHERE index_name = :n', {"n": sp.inf})
    out["inferred"] = rows[0][0] if rows else None
    _, rows = await _rows(conn, f'SELECT COUNT(*) FROM "{NET}#RDF_VMODEL_INFO" WHERE virtual_model_name = :n', {"n": sp.coll})
    out["collection"] = rows[0][0] > 0
    return out


async def status(conn, sp: Space) -> dict:
    """그래프마다의 건수 · 추론의 상태와 건수 · 묶음 · 온톨로지의 판(코드의 어휘와 같은가)."""
    ex = await _existing(conn, sp)
    counts: dict[str, int] = {}
    have = [n for n in sp.all_graphs if n in ex["graphs"]]
    if have:
        sql = " UNION ALL ".join(f"SELECT '{n}', COUNT(*) FROM {_view('RDFM', n)}" for n in have)
        _, rows = await _rows(conn, sql)
        counts = {r[0]: int(r[1]) for r in rows}
    inferred = {"name": sp.inf, "exists": ex["inferred"] is not None, "status": ex["inferred"], "triples": 0}
    if inferred["exists"]:
        try:
            _, rows = await _rows(conn, f"SELECT COUNT(*) FROM {_view('RDFI', sp.inf)}")
            inferred["triples"] = int(rows[0][0])
        except Exception as e:                    # 만들다 실패한 추론(FAILED)은 뷰가 없을 수 있다
            logger.warning("[di] 추론 그래프 %s 의 건수를 읽지 못했다: %s", sp.inf, _first(e))
    version = None
    if sp.graph("ONTO") in ex["graphs"]:
        _, rows = await _rows(conn, f"SELECT o FROM ({rdf.triple_sql(_view('RDFM', sp.graph('ONTO')))}) WHERE s = :s AND p = :p",
                              {"s": O.VOCAB_IRI, "p": O.OWL_NS + "versionInfo"})
        version = rows[0][0] if rows else None
    graphs = [{"layer": k, "label": O.LAYER_LABELS[k], "name": sp.graph(k), "exists": sp.graph(k) in ex["graphs"],
               "triples": counts.get(sp.graph(k), 0), "inferred_from": k == "ONTO" or k in O.INFER_LAYERS} for k in GRAPH_LAYERS]
    ready = all(g["exists"] for g in graphs) and inferred["status"] == "VALID" and ex["collection"]
    return {"space": sp.key, "label": sp.label, "namespace": sp.ns, "network": ex["network"], "network_name": NET, "graphs": graphs,
            "inferred": inferred, "collection": {"name": sp.coll, "exists": ex["collection"]}, "ready": ready,
            "onto_version": version, "onto_current": version == O.tbox_version(), "rulebase": RULEBASE}


def stats_off(known: int | None, actual: int) -> bool:
    """그래프의 통계가 실제와 크게 어긋났는가 — 줄이 있는데 모은 적이 없거나, 0줄로 모았거나, 열 배 넘게 다르다.

    층을 바꿀 때마다 통계를 다시 모으지는 않는다(모으면 그 표에 기댄 커서가 차례로 다시 풀이된다). 비워진 층도 다시 모으지 않는다 —
    다시 채울 때 또 모아야 해서다. 변경 층의 줄 수를 옵티마이저가 0 으로 알면 경로를 변경마다 다시 푸는 계획을 고를 수 있다(설계 3.4).
    """
    if actual <= 0:
        return False
    return known is None or known <= 0 or not (known / 10 <= actual <= known * 10)


async def _known_rows(conn, model_id: int) -> int | None:
    """옵티마이저가 아는 그 그래프의 줄 수(파티션 통계). 모은 적이 없으면 None."""
    _, rows = await _rows(conn, "SELECT num_rows FROM user_tab_partitions WHERE table_name = :t AND partition_name = :p",
                          {"t": f"{NET}#RDF_LINK$", "p": f"MODEL_{int(model_id)}"})
    return int(rows[0][0]) if rows and rows[0][0] is not None else None


async def leftovers(conn, sp: Space) -> list[str]:
    """그 묶음의 이름이 든 오브젝트 — 지운 뒤에는 비어 있어야 한다."""
    _, rows = await _rows(conn, "SELECT object_name FROM user_objects WHERE object_name LIKE :p ESCAPE '\\' ORDER BY 1",
                          {"p": f"{NET}#%{sp.prefix.replace('_', chr(92) + '_')}{chr(92)}_%"})
    return [r[0] for r in rows]


# ── 만들기 · 지우기 · 층 바꾸기 ──────────────────────────────────────────────
class _Runner:
    """문장을 하나씩 돌리며 단계를 알린다(SSE 에 그대로 싣는 모양 — `rdf.create_set` 과 같다)."""

    def __init__(self, conn, on_step=None):
        self.conn, self.on_step, self.steps = conn, on_step, []

    async def emit(self, d: dict) -> None:
        self.steps.append(d)
        if self.on_step:
            await self.on_step(d)

    async def run(self, key: str, label: str, sql: str, many: list[dict] | None = None, commit: bool = True) -> None:
        """commit=False 면 커밋하지 않는다 — 여러 문장을 한 트랜잭션으로 묶을 때(부르는 쪽이 끝에 커밋한다)."""
        await self.emit({"key": key, "label": label, "status": "running", "sql": sql})
        t = time.time()
        try:
            async with self.conn.cursor() as cur:
                if many is None:
                    await cur.execute(sql)
                else:
                    for k in range(0, len(many), INSERT_BATCH):
                        await cur.executemany(sql, many[k:k + INSERT_BATCH])
            if commit:
                await self.conn.commit()
        except Exception as e:
            ms = int((time.time() - t) * 1000)
            await self.emit({"key": key, "label": label, "status": "failed", "sql": sql, "elapsed_ms": ms, "error": _first(e)})
            raise DiError(f"{label} 에서 멈췄습니다: {_first(e)}") from e
        await self.emit({"key": key, "label": label, "status": "done", "sql": sql, "elapsed_ms": int((time.time() - t) * 1000),
                         "rows": len(many) if many is not None else None})

    def done(self) -> list[dict]:
        return [s for s in self.steps if s["status"] != "running"]


def _dedupe(triples: list[O.Triple]) -> list[O.Triple]:
    return list(dict.fromkeys(triples))


def overlaps(layers: dict[str, list[O.Triple]]) -> list[tuple[O.Triple, list[str]]]:
    """같은 사실이 추론에 들어가는 두 층에 함께 있는 것 — 근거가 어느 층을 가리킬지 알 수 없게 된다(규칙이 뽑은 것이 먼저다)."""
    seen: dict[O.Triple, list[str]] = {}
    for k in O.INFER_LAYERS:
        for t in _dedupe(layers.get(k, [])):
            seen.setdefault(t, []).append(k)
    return [(t, ks) for t, ks in seen.items() if len(ks) > 1]


async def _drop_all(r: _Runner, sp: Space, ex: dict, stmts: dict[str, str]) -> None:
    if ex["collection"]:
        await r.run("drop", "옛 그래프 묶음 지우기", stmts["drop_collection"])
    if ex["inferred"] is not None:
        await r.run("drop", "옛 추론 그래프 지우기", stmts["drop_infer"])
    for k in reversed(GRAPH_LAYERS):
        if sp.graph(k) in ex["graphs"]:
            await r.run("drop", f"옛 그래프 지우기 — {O.LAYER_LABELS[k]}", stmts["drop_graph"].format(graph=sp.graph(k)))


async def build(sp: Space, layers: dict[str, list[O.Triple]], on_step=None, onto: list[O.Triple] | None = None) -> dict:
    """묶음 한 벌을 처음부터 만든다 — (있으면 지우고) 어휘 → 추론 → 사실 → 추론(더한 만큼만) → 묶음 → 통계. 단계마다 on_step(dict).

    추론을 둘로 나누는 까닭: 다 넣고 한 번에 하는 전체 추론은 추론 엔진의 내부 문장 하나(하위 관계를 퍼뜨리는 규칙)가 작업 표를 후보 줄마다
    통째로 읽어 규모에서 23~24분이 걸린다. 어휘만 든 그래프의 전체 추론은 13초이고, 그 뒤에 넣은 사실은 더한 만큼만 추론해 2분 남짓이다.
    추론이 만든 것은 같다(29,520건 · 관계별 건수 · 표적 38개의 답 · 근거 — 설계 3.4 의 ①). `build(sp, {})` 뒤 `extend(sp, layers)` 와 같은 일이다.

    추론 밖의 그래프 둘(속성 · 변경)은 추론에 드는 사실을 다 넣은 뒤에 만든다 — 그래프 여섯이 다 있다는 것이 「넣기가 거기까지 갔다」 는 표시가
    되어, 넣다가 죽은 묶음을 `finish` 가 다 된 것으로 잘못 마무리하지 않는다. 추론 도중 접속이 끊기면 다시 붙어 이어 간다(`_infer`).
    """
    unknown = [k for k in layers if k not in O.LAYERS]
    if unknown:
        raise DiError(f"모르는 층입니다: {', '.join(unknown)}")
    dup = overlaps(layers)
    if dup:
        raise DiError(f"같은 사실이 관계 층 둘에 함께 있습니다({len(dup)}건) — 규칙이 뽑은 사실은 LLM 층에 다시 넣지 않습니다.")
    data = {"ONTO": _dedupe(onto if onto is not None else O.tbox()), **{k: _dedupe(layers.get(k, [])) for k in O.LAYERS}}
    conn = await connect_standalone(call_timeout_ms=BUILD_TIMEOUT_MS, keepalive_min=KEEPALIVE_MIN)
    r = _Runner(conn, on_step)
    t0 = time.time()
    try:
        owner = await _owner(conn)
        stmts = statements(sp, owner)
        ex = await _existing(conn, sp)
        if not ex["network"]:
            await r.run("network", "RDF 네트워크", stmts["network"])
        await _drop_all(r, sp, ex, stmts)

        async def graph(k: str) -> None:
            await r.run(f"graph:{k}", f"그래프 — {O.LAYER_LABELS[k]}", stmts["graph"].format(graph=sp.graph(k)))

        async def insert(k: str) -> None:
            if data[k]:
                await r.run(f"insert:{k}", f"트리플 넣기 — {O.LAYER_LABELS[k]} ({len(data[k]):,}건)", stmts["insert"].format(graph=sp.graph(k)),
                            many=[{"s": s, "p": p, "o": o} for s, p, o in data[k]])

        for k in ("ONTO", *O.INFER_LAYERS):         # 추론이 보는 그래프 넷 — 추론 그래프를 만들 때 모두 있어야 한다
            await graph(k)
        await insert("ONTO")
        await _infer(r, sp, stmts, "infer:onto", f"추론 — {RULEBASE}, 어휘만 (근거 포함)")
        for k in O.INFER_LAYERS:
            await insert(k)
        for k in O.LAYERS:                          # 추론 밖의 그래프 — 여기까지 왔다는 표시이기도 하다(위 설명)
            if k not in O.INFER_LAYERS:
                await graph(k)
                await insert(k)
        if any(data[k] for k in O.INFER_LAYERS):
            await _infer(r, sp, stmts, "infer", f"추론 — {RULEBASE}, 사실을 더한 만큼 (근거 포함)")
        await r.run("collection", "그래프 묶음", stmts["collection"])
        await r.run("stats", "옵티마이저 통계", stmts["stats"])
        return {"steps": r.done(), "elapsed_ms": int((time.time() - t0) * 1000), **await status(r.conn, sp)}
    finally:
        await _close(r.conn)


async def drop(sp: Space, on_step=None) -> dict:
    """묶음의 그래프를 모두 지운다(묶음 → 추론 → 그래프). 네트워크는 남긴다."""
    conn = await connect_standalone(call_timeout_ms=300_000)
    r = _Runner(conn, on_step)
    try:
        owner = await _owner(conn)
        ex = await _existing(conn, sp)
        if ex["network"]:
            await _drop_all(r, sp, ex, statements(sp, owner))
        left = await leftovers(conn, sp) if ex["network"] else []
        return {"space": sp.key, "steps": r.done(), "dropped": len(r.done()), "leftovers": left}
    finally:
        await _close(conn)


async def extend(sp: Space, layers: dict[str, list[O.Triple]], on_step=None, infer: bool = True) -> dict:
    """있는 묶음에 사실을 **더한다** — 문서 한 건을 더 올렸을 때. 넣고 나서 추론을 다시 부르면 더한 만큼만 추론한다(`INC=T`).

    더하기만 한다(지우지 않는다) — 추론에 들어가는 층에서 한 건이라도 지우면 전체 추론을 다시 해야 해서, 고치거나 지울 때는 build 로 다시 만든다.
    추론은 그것이 낡았을 때만 부른다(추론에 들어가는 층에 더했거나, 상태가 VALID 가 아닐 때) — `extend(sp, {})` 는 낡은 추론만 다시 맞춘다.
    infer=False 면 넣기만 한다(문서 여러 건을 잇달아 넣고 추론은 끝에 한 번). 그동안 추론의 상태는 VALID 가 아니고, 질의는
    `index_status` 를 줘야 옛 추론 결과로 답한다.
    """
    unknown = [k for k in layers if k not in O.LAYERS]
    if unknown:
        raise DiError(f"모르는 층입니다: {', '.join(unknown)}")
    data = {k: _dedupe(v) for k, v in layers.items() if v}
    conn = await connect_standalone(call_timeout_ms=BUILD_TIMEOUT_MS, keepalive_min=KEEPALIVE_MIN)
    r = _Runner(conn, on_step)
    t0 = time.time()
    try:
        owner = await _owner(conn)
        ex = await _existing(conn, sp)
        missing = [n for n in sp.all_graphs if n not in ex["graphs"]]
        if missing or ex["inferred"] is None:
            raise DiError(f"{sp.label} 묶음이 다 만들어져 있지 않습니다 — 먼저 묶음을 만드세요.")
        stmts = statements(sp, owner)
        for k, triples in data.items():
            await r.run(f"insert:{k}", f"트리플 더하기 — {O.LAYER_LABELS[k]} ({len(triples):,}건)", stmts["insert"].format(graph=sp.graph(k)),
                        many=[{"s": s, "p": p, "o": o} for s, p, o in triples])
        if infer and (ex["inferred"] != "VALID" or any(k in O.INFER_LAYERS for k in data)):
            if await _infer(r, sp, stmts, "infer", f"추론 — {RULEBASE} (더한 만큼만)") and not (await _existing(r.conn, sp))["collection"]:
                await r.run("collection", "그래프 묶음", stmts["collection"])      # 끝나지 못한 추론을 지웠다면 그것을 쓰던 묶음도 함께 지워졌다
            await r.run("stats", "옵티마이저 통계", stmts["stats"])
        return {"steps": r.done(), "elapsed_ms": int((time.time() - t0) * 1000), **await status(r.conn, sp)}
    finally:
        await _close(r.conn)


async def replace_layer(sp: Space, layer: str, triples: list[O.Triple], on_step=None) -> dict:
    """추론 밖의 층(속성 · 변경)을 통째로 바꾼다 — 지우고 다시 넣는다(한 트랜잭션). 추론은 그대로다.

    그래프를 비우는 DDL(`TRUNCATE_RDF_GRAPH`)을 쓰지 않는다 — DDL 은 네트워크의 표에 기댄 질의의 커서를 모두 무효로 만들어, 바꾼 뒤의 질의가
    하나하나 다시 풀이된다(설계 3.4). DML 이면 커서가 살아 있고, 읽는 쪽은 옛 것 아니면 새 것만 본다.
    그 층의 통계는 실제와 크게 어긋났을 때만 다시 모은다(`stats_off` — 빈 층에 처음 넣을 때가 그렇다).
    """
    if layer not in O.LAYERS:
        raise DiError(f"모르는 층입니다: {layer}")
    if layer in O.INFER_LAYERS:
        raise DiError("추론에 들어가는 층은 이렇게 바꾸지 않습니다 — 지우면 추론 전체를 다시 해야 합니다(build).")
    data = _dedupe(triples)
    conn = await connect_standalone(call_timeout_ms=300_000)
    r = _Runner(conn, on_step)
    t0 = time.time()
    try:
        owner = await _owner(conn)
        ex = await _existing(conn, sp)
        g = sp.graph(layer)
        if g not in ex["graphs"]:
            raise DiError(f"{sp.label} 묶음의 그래프가 없습니다 — 먼저 묶음을 만드세요.")
        stmts = statements(sp, owner)
        await r.run(f"clear:{layer}", f"옛 것 지우기 — {O.LAYER_LABELS[layer]}", stmts["clear"].format(graph=g), commit=False)
        if data:
            await r.run(f"insert:{layer}", f"트리플 넣기 — {O.LAYER_LABELS[layer]} ({len(data):,}건)", stmts["insert"].format(graph=g),
                        many=[{"s": s, "p": p, "o": o} for s, p, o in data], commit=False)
        await conn.commit()                     # 여기까지 오지 못하면 접속을 닫으며 되돌아간다 — 옛 층이 그대로 남는다
        if stats_off(await _known_rows(conn, ex["graphs"][g]), len(data)):
            await r.run(f"stats:{layer}", f"옵티마이저 통계 — {O.LAYER_LABELS[layer]}", stmts["stats_graph"].format(graph=g))
        return {"steps": r.done(), "elapsed_ms": int((time.time() - t0) * 1000), **await status(conn, sp)}
    finally:
        await _close(conn)


# ── 동기화 ───────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Plan:
    """그래프를 원하는 사실에 맞추는 방법."""
    how: str                                    # none | finish | replace | extend | build — 뒤로 갈수록 오래 걸린다
    why: str
    add: dict[str, list[O.Triple]]              # 추론에 드는 층에 더할 사실
    replace: tuple[str, ...]                    # 통째로 갈아 끼울 층(속성 · 변경)
    removed: int = 0                            # 추론에 드는 층에서 없어지는 사실


def plan_sync(st: dict, current: dict[str, list[O.Triple]], wanted: dict[str, list[O.Triple]]) -> Plan:
    """지금 상태(`status`)와 든 사실(`read_layers`), 원하는 사실 → 가장 싼 방법. 순수 함수다.

    추론에 든 그래프에서 한 건이라도 지우면 추론 전체를 다시 해야 하고, 그 추론은 처음부터 나눠 만드는 것(`build`)보다 오래 걸린다 — 그래서 없어지는
    사실이 하나라도 있으면 build 다. 더하기만 있으면 더한 만큼만 추론한다.
    """
    def build(why: str, removed: int = 0) -> Plan:
        return Plan("build", why, {}, (), removed)

    if not all(g["exists"] for g in st["graphs"]):
        return build("그래프가 없거나 만들다 말았다")
    if not st["onto_current"]:
        return build(f"어휘가 바뀌었다({st['onto_version']} → {O.tbox_version()})")
    have = {k: set(current.get(k, [])) for k in O.LAYERS}
    want = {k: _dedupe(wanted.get(k, [])) for k in O.LAYERS}
    gone = sum(len(have[k] - set(want[k])) for k in O.INFER_LAYERS)
    if gone:
        return build(f"추론에 든 사실 {gone:,}건이 없어지거나 바뀌었다", gone)
    if st["inferred"]["status"] not in ("VALID", "INCOMPLETE"):
        return build(f"추론이 끝나지 못했다({st['inferred']['status'] or '없음'})")
    add = {k: [t for t in want[k] if t not in have[k]] for k in O.INFER_LAYERS}
    add = {k: v for k, v in add.items() if v}
    swap = tuple(k for k in O.LAYERS if k not in O.INFER_LAYERS and have[k] != set(want[k]))
    if add or st["inferred"]["status"] == "INCOMPLETE":
        return Plan("extend", f"추론에 드는 사실 {sum(map(len, add.values())):,}건이 늘었다" if add else "더한 사실을 아직 추론하지 않았다", add, swap)
    if swap:
        return Plan("replace", f"{' · '.join(O.LAYER_LABELS[k] for k in swap)} 층만 다르다", {}, swap)
    if not st["collection"]["exists"]:
        return Plan("finish", "그래프 묶음이 없다", {}, ())
    return Plan("none", "그래프가 이미 같다", {}, ())


async def read_layers(conn, sp: Space, layers: tuple[str, ...] = O.LAYERS) -> dict[str, list[O.Triple]]:
    """층 그래프에 지금 든 사실 → 넣을 때와 같은 모양의 트리플(`<IRI>` · `"글"@ko` · `"7"^^<…decimal>`).

    목적어는 넣은 그대로의 값(`end_node_id`)을 읽는다 — 뷰에는 같은 뜻의 값을 하나로 맞춘 표준형(`canon_end_node_id`)도 있다. 넣은 글과 비교하려면 앞의 것이다.
    """
    out: dict[str, list[O.Triple]] = {}
    for k in layers:
        rows = await _bulk(conn, "SELECT s.value_name, p.value_name, NVL(o.value_name, TO_CHAR(SUBSTR(o.long_value, 1, 2000))), o.value_type, o.language_type, "
                                 f"o.literal_type FROM {_view('RDFM', sp.graph(k))} l JOIN {VALUES} s ON s.value_id = l.start_node_id "
                                 f"JOIN {VALUES} p ON p.value_id = l.p_value_id JOIN {VALUES} o ON o.value_id = l.end_node_id")
        out[k] = [(f"<{s}>", f"<{p}>", f"<{o}>" if kind == "UR" else f'"{o}"' + (f"@{lang}" if lang else f"^^<{dt}>" if dt else ""))
                  for s, p, o, kind, lang, dt in rows]
    return out


async def sync(sp: Space, layers: dict[str, list[O.Triple]], on_step=None, rebuild: bool = False) -> dict:
    """그래프를 원하는 사실(`layers` — 층 전부)에 맞춘다. 방법은 `plan_sync` 가 고른다. 끝난 뒤에는 든 사실을 다시 읽어 같은지 본다.

    앞의 만들기가 끊겨 DB 에서 추론이 아직 돌고 있으면 끝나기를 기다린 뒤에 고른다. rebuild=True 면 비교하지 않고 처음부터 만든다.
    """
    wanted = {k: _dedupe(layers.get(k, [])) for k in O.LAYERS}
    dup = overlaps(wanted)
    if dup:                                     # 만들기 전에 거부한다 — 지운 뒤에 알면 그래프가 없는 채로 남는다
        raise DiError(f"같은 사실이 관계 층 둘에 함께 있습니다({len(dup)}건) — 규칙이 추출한 사실은 LLM 층에 다시 넣지 않습니다.")
    t0 = time.time()
    conn = await _reconnect(t0 + 60)
    r = _Runner(conn, on_step)
    try:
        ex = await _existing(conn, sp)
        if ex["inferred"] is not None:
            await _settle_inference(conn, r, sp, statements(sp, await _owner(conn)), t0 + BUILD_TIMEOUT_MS / 1000)
        st = await status(conn, sp)
        whole = all(g["exists"] for g in st["graphs"])
        plan = Plan("build", "처음부터 다시 만들라고 했다", {}, ()) if rebuild else plan_sync(st, await read_layers(conn, sp) if whole else {}, wanted)
    finally:
        await _close(conn)
    steps = r.done()
    if plan.how == "build":
        steps += (await build(sp, wanted, on_step))["steps"]
    if plan.how == "extend":
        steps += (await extend(sp, plan.add, on_step))["steps"]
    for k in plan.replace:
        steps += (await replace_layer(sp, k, wanted[k], on_step))["steps"]
    if plan.how == "finish" or (plan.how == "extend" and not st["collection"]["exists"]):
        steps += (await finish(sp, on_step))["steps"]
    conn = await _reconnect(time.time() + 60)
    try:
        st = await status(conn, sp)
        if plan.how != "none":
            now = await read_layers(conn, sp)
            off = {O.LAYER_LABELS[k]: len(set(now[k]) ^ set(wanted[k])) for k in O.LAYERS if set(now[k]) != set(wanted[k])}
            if off:
                raise DiError(f"그래프에 든 사실이 넣은 것과 다릅니다: {', '.join(f'{k} {n:,}건' for k, n in off.items())}")
        if not st["ready"]:
            raise DiError(f"그래프를 맞췄는데 질의할 수 있는 상태가 아닙니다(추론 {st['inferred']['status'] or '없음'}).")
    finally:
        await _close(conn)
    return {**st, "how": plan.how, "why": plan.why, "added": sum(map(len, plan.add.values())), "removed": plan.removed, "replaced": list(plan.replace),
            "steps": steps, "elapsed_ms": int((time.time() - t0) * 1000)}


def connection_lost(e: BaseException | None) -> bool:
    """접속이 끊겨서 난 오류인가(원인 사슬까지 본다) — 그렇다면 DB 의 호출은 끝까지 돌 수 있다."""
    seen = 0
    while e is not None and seen < 6:
        if any(code in str(e) for code in _LOST):
            return True
        e, seen = e.__cause__, seen + 1
    return False


async def _close(conn) -> None:
    try:
        await conn.close()
    except Exception as e:                      # 끊긴 접속은 닫을 때도 오류를 낸다
        logger.warning("[di] 접속을 닫지 못했다: %s", _first(e))


async def inference_running(conn, sp: Space) -> bool | None:
    """그 묶음의 추론 호출이 지금 DB 에서 도는가. 도는 동안 상태는 `FAILED` 로 보여서 상태만으로는 가릴 수 없다. 읽지 못하면 None."""
    like = f"BEGIN SEM_APIS.CREATE_INFERRED_GRAPH('{sp.inf}',".replace("_", "!_") + "%"
    try:
        _, rows = await _rows(conn, "SELECT COUNT(*) FROM gv$sql WHERE users_executing > 0 AND sql_text LIKE :p ESCAPE '!'", {"p": like})
        return rows[0][0] > 0
    except Exception as e:
        logger.warning("[di] 도는 추론을 gv$sql 에서 읽지 못했다: %s", _first(e))
        return None


async def _infer(r: _Runner, sp: Space, stmts: dict[str, str], key: str, label: str) -> bool:
    """추론을 부른다. 부른 접속이 끊기면 다시 붙어 DB 의 추론이 끝나기를 기다리고, 그 접속으로 이어 간다. 그렇게 이어 갔으면 True.

    접속이 끊겨도 DB 의 호출은 끝까지 돈다 — 그동안 또 부르지 않고 기다린다(도는 추론은 지워지지도 않는다). 기다린 끝에 추론이 `VALID` 가 아니면
    (끝나지 못한 채 남아 지웠거나, 없다) 다시 부른다. 러너의 접속(`r.conn`)이 새것으로 바뀌므로 부른 쪽은 그 뒤로 `r.conn` 을 쓴다.
    """
    try:
        await r.run(key, label, stmts["infer"])
        return False
    except DiError as e:
        if not connection_lost(e):
            raise
    logger.warning("[di] %s 묶음의 추론(%s) 도중 접속이 끊겼다 — 다시 붙어 끝나기를 기다린다", sp.key, key)
    deadline = time.time() + BUILD_TIMEOUT_MS / 1000
    await _close(r.conn)
    r.conn = await _reconnect(deadline)
    ex = await _settle_inference(r.conn, r, sp, stmts, deadline)
    if ex["inferred"] != "VALID":
        await r.run(key, f"{label} — 다시", stmts["infer"])
    return True


async def _reconnect(deadline: float):
    """망이 돌아올 때까지 다시 붙어 본다."""
    while True:
        try:
            return await connect_standalone(call_timeout_ms=BUILD_TIMEOUT_MS, keepalive_min=KEEPALIVE_MIN)
        except Exception as e:
            if time.time() > deadline:
                raise DiError(f"DB 에 다시 붙지 못했습니다: {_first(e)}") from e
            logger.warning("[di] 다시 붙지 못했다, %s초 뒤에 또 본다: %s", WAIT_STEP_S, _first(e))
            await asyncio.sleep(WAIT_STEP_S)


async def _settle_inference(conn, r: _Runner, sp: Space, stmts: dict[str, str], deadline: float) -> dict:
    """도는 추론이 끝날 때까지 기다리고, 끝나지 못한 채 남은 추론(FAILED)은 지운다. 돌려주는 것은 그 뒤의 `_existing`.

    「도는 중」 과 「실패」 는 상태가 같다(FAILED). 도는 호출이 보이지 않을 때만 지우는데, 그래도 도는 중이면 DB 가 지우기를 거부한다(ORA-55330)
    — 그때도 기다린다. 추론 그래프를 지우면 그것을 쓰는 묶음도 함께 지워진다.
    """
    t0, waiting = time.time(), False
    while True:
        ex = await _existing(conn, sp)
        running = await inference_running(conn, sp)
        if not running and ex["inferred"] == "FAILED":
            try:
                async with conn.cursor() as cur:        # 거부될 수 있는 시도라 단계로 알리지 않는다 — 지워졌을 때만 적는다
                    await cur.execute(stmts["drop_infer"])      # 그 추론을 쓰는 묶음도 함께 지워진다(실측) — 뒤에서 다시 만든다
                await r.emit({"key": "drop", "label": "끝나지 못한 추론 그래프 지우기", "status": "done", "sql": stmts["drop_infer"],
                              "elapsed_ms": 0, "rows": None})
                continue
            except Exception as e:
                if "ORA-55330" not in str(e):
                    raise DiError(f"끝나지 못한 추론 그래프를 지우지 못했습니다: {_first(e)}") from e
                running = True
        if not running:
            if waiting:
                await r.emit({"key": "infer", "label": "추론 — DB 에서 도는 것을 기다렸다", "sql": stmts["infer"], "rows": None,
                              "status": "done" if ex["inferred"] == "VALID" else "failed", "elapsed_ms": int((time.time() - t0) * 1000)})
            return ex
        if not waiting:
            waiting = True
            await r.emit({"key": "infer", "label": "추론 — DB 에서 도는 것을 기다린다", "status": "running", "sql": stmts["infer"]})
        if time.time() > deadline:
            raise DiError("추론이 제한 시간 안에 끝나지 않았습니다 — DB 에서는 계속 돌 수 있습니다. 잠시 뒤 다시 마무리하세요.")
        await asyncio.sleep(WAIT_STEP_S)


async def finish(sp: Space, on_step=None, wait_ms: int = BUILD_TIMEOUT_MS) -> dict:
    """끊긴 만들기를 마무리한다 — 도는 추론이 끝나기를 기다리고, 남은 단계(추론 · 묶음 · 통계)를 한다. 다 되어 있으면 통계만 다시 모은다.

    추론을 부른 접속이 끊겨도(그 프로세스가 죽어도) DB 의 추론은 끝까지 돈다. 그래프가 다 있지 않으면 마무리할 수 없다(build 로 다시 만든다) —
    build 는 추론 밖의 그래프 둘을 맨 나중에 만들므로, 그래프가 다 있다는 것은 추론에 드는 사실을 다 넣었다는 뜻이다. 맨 마지막에 넣는 변경 층이
    다 들어갔는지는 여기서 알 수 없다(돌려주는 층별 건수로 부른 쪽이 본다. 모자라면 `replace_layer` 로 다시 넣는다).
    끝나지 못한 추론을 지우고 다시 하는 추론은 「다 들어 있는 그래프의 전체 추론」 이라 큰 묶음에서는 오래 걸린다(규모에서 23~25분) —
    그럴 때는 build 로 처음부터 다시 만드는 편이 빠르다(4분).
    """
    t0 = time.time()
    deadline = t0 + wait_ms / 1000
    conn = await _reconnect(deadline)
    r = _Runner(conn, on_step)
    try:
        owner = await _owner(conn)
        stmts = statements(sp, owner)
        ex = await _existing(conn, sp)
        missing = [n for n in sp.all_graphs if n not in ex["graphs"]]
        if missing:
            raise DiError(f"{sp.label} 묶음의 그래프가 다 있지 않습니다 — 묶음을 처음부터 다시 만드세요.")
        ex = await _settle_inference(conn, r, sp, stmts, deadline)
        if ex["inferred"] != "VALID":           # 없다(지웠다) · 낡았다 — 만든다(낡은 것은 더한 만큼만)
            await r.run("infer", f"추론 — {RULEBASE} (근거 포함)", stmts["infer"])
        if not ex["collection"]:
            await r.run("collection", "그래프 묶음", stmts["collection"])
        await r.run("stats", "옵티마이저 통계", stmts["stats"])
        return {"steps": r.done(), "elapsed_ms": int((time.time() - t0) * 1000), **await status(conn, sp)}
    finally:
        await _close(conn)


def stale_status(st: dict) -> str | None:
    """추론이 낡았을 때 질의에 줄 상태(INCOMPLETE = 더한 것이 있다 · INVALID = 지운 것이 있다). 최신이면 None.

    낡은 채로는 `index_status` 없이 물으면 DB 가 거부한다(ORA-20000 … does not have the requested status). 그 상태를 주면 **옛 추론 결과**로
    답하므로, 부르는 쪽이 화면에 그렇게 알린다."""
    s = (st.get("inferred") or {}).get("status")
    return s if s in INDEX_STATUSES else None


# ── 질의 (SEM_MATCH) ─────────────────────────────────────────────────────────
def match_options(depth: int | None = None) -> str:
    """질의 옵션 — 깊이를 주면 경로를 그 걸음 수까지만 따라간다. 안 주거나 `MAX_DEPTH` 보다 깊으면 한도 없음."""
    if depth is None:
        return MATCH_OPTIONS
    if isinstance(depth, bool) or not isinstance(depth, int) or depth < 1:
        raise DiError(f"경로의 깊이는 1 이상의 정수입니다: {depth!r}")
    return MATCH_OPTIONS if depth > MAX_DEPTH else f" ALL_MAX_PP_DEPTH({depth}) "


def match_sql(sp: Space, sparql: str, owner: str, layers: tuple[str, ...] | None = None, index_status: str | None = None,
              limit: int | None = None, depth: int | None = None) -> str:
    """묶음 이름으로 묻는 SQL. layers 를 주면 그 층의 그래프만 추론 없이 묻는다(적힌 사실만).

    index_status = 추론이 최신이 아닐 때(INCOMPLETE · INVALID) 그 상태로도 답하게 한다 — 부르는 쪽이 화면에 알리고 고른다.
    depth = 경로(`+` · `*`)를 따라갈 걸음 수 — **그래프에서 잰 값만** 준다(`di_paths.path_depth`). 안 주면 한도 없이 따라간다.
    """
    if index_status is not None and index_status not in INDEX_STATUSES:
        raise DiError(f"모르는 추론 상태입니다: {index_status}")
    models = _models([sp.graph(k) for k in layers]) if layers else f"'{sp.coll}'"
    ist = f"'{index_status}'" if index_status else "NULL"
    sql = (f"SELECT * FROM TABLE(SEM_MATCH(\n'{sql_literal(O.prefixes(sp.ns) + sparql)}',\n"
           f"  SEM_MODELS({models}), NULL, NULL, NULL, {ist}, '{match_options(depth)}', NULL, NULL,\n  '{owner}', '{NET}'))")
    return sql + (f"\nFETCH FIRST {int(limit)} ROWS ONLY" if limit else "")


def _cells(cols: list[str], rows: list[tuple], ns: str) -> tuple[list[str], list[list[dict]]]:
    """SEM_MATCH 의 줄 — 변수마다 값과 `변수$RDFVTYP`(URI · LIT · BLN) · `변수$RDFLANG` 이 같이 온다."""
    names = [c for c in cols if "$" not in c]
    at = {c: i for i, c in enumerate(cols)}
    out = []
    for r in rows:
        line = []
        for n in names:
            val = r[at[n]]
            vt = r[at[f"{n}$RDFVTYP"]] if f"{n}$RDFVTYP" in at else None
            kind = "none" if val is None else ("uri" if vt == "URI" else ("bnode" if vt == "BLN" else "literal"))
            line.append({"v": val, "short": O.short(val, ns) if kind == "uri" else val, "kind": kind,
                         "lang": r[at[f"{n}$RDFLANG"]] if f"{n}$RDFLANG" in at else None})
        out.append(line)
    return [n.lower() for n in names], out


async def select(conn, sp: Space, sparql: str, *, layers: tuple[str, ...] | None = None, index_status: str | None = None,
                 limit: int | None = None, depth: int | None = None) -> dict:
    """SPARQL SELECT 를 실행한다(앱이 만든 문장만 — 화면의 글은 `rdf.check_sparql` 을 거친 뒤에 넘긴다). 틀리면 DiError.

    depth = 경로를 따라갈 걸음 수(그래프에서 잰 값 — `match_sql`). 조문 사이의 경로가 든 질의(`di_queries.Query.path`)에 준다.
    """
    owner = await _owner(conn)
    sql = match_sql(sp, sparql, owner, layers, index_status, limit, depth)
    t = time.time()
    try:
        cols, rows = await _rows(conn, sql)
    except Exception as e:
        hint = rdf.java_hint(str(e))
        raise DiError(f"질의가 실패했습니다: {_first(e)}" + (f" — {hint}" if hint else "")) from e
    names, lines = _cells(cols, rows, sp.ns)
    return {"columns": names, "rows": lines, "count": len(lines), "sql": sql, "elapsed_ms": int((time.time() - t) * 1000)}


def tuples(result: dict) -> list[tuple[str, ...]]:
    """질의 결과를 짧은 이름의 줄로(정렬) — 없는 값은 빈 글."""
    return sorted(tuple("" if c["v"] is None else str(c["short"]) for c in line) for line in result["rows"])


# ── 근거 · 한 단계 관계 (SQL 로 읽는다) ──────────────────────────────────────
async def _bulk(conn, sql: str, binds: dict | None = None) -> list[tuple]:
    """줄이 많은 질의 — 한 번에 많이 받아 온다."""
    async with conn.cursor() as cur:
        cur.arraysize = BULK_ROWS
        cur.prefetchrows = BULK_ROWS + 1
        await cur.execute(sql, binds or {})
        return await cur.fetchall()


_TOKEN = re.compile(r"[0-9A-F]+(?:_[0-9A-F]+){3}")
Key = tuple[int, int, int]


class Proofs:
    """추론 그래프의 근거 — 추론이 만든 사실마다 (규칙 이름, 쓴 사실들). 쓴 사실이 다시 추론이면 잎까지 내려간다.

    쓴 사실이 어느 층의 것인지는 **그래프 번호만으로 정하지 않는다.** 더한 만큼만 한 추론(`INC=T`)은 새로 넣은 사실을 근거에 추론 그래프의
    번호로 적는다(실측 — 하위 관계 규칙의 재료, 사슬의 재료 일부). 그래서 번호가 추론 그래프의 것이어도 추론이 만든 줄이 아니면 적힌 사실이고,
    그 층은 층 그래프에서 찾은 것(`written`)으로 정한다. 어디에서도 찾지 못한 사실의 층은 「?」 다.
    """

    def __init__(self, layer_of: dict[int, str], rows: dict[Key, tuple[str, list[tuple[int, Key]]]], names: dict[int, str], ns: str,
                 written: dict[Key, str] | None = None):
        self.layer_of, self.rows, self.names, self.ns = layer_of, rows, names, ns
        self.written = written or {}
        self._ids = {n: i for i, n in names.items()}
        self._leaf: dict[Key, frozenset[str]] = {}

    def layer(self, model: int, key: Key) -> str:
        """근거에 적힌 사실 하나의 층 — INF(추론이 만든 줄) · 적힌 층(ONTO · STR · REL · LLM) · 「?」(어디에도 없다)."""
        layer = self.layer_of.get(model, "?")
        if layer != "INF" or key in self.rows:
            return layer
        return self.written.get(key, "?")

    def key(self, s: str, p: str, o: str) -> Key | None:
        """온전한 IRI 셋 → 값 번호 셋(추론 그래프에 없는 이름이면 None)."""
        try:
            return self._ids[s], self._ids[p], self._ids[o]
        except KeyError:
            return None

    def name(self, vid: int) -> str:
        return O.short(self.names.get(vid) or f"#{vid:X}", self.ns)

    def leaf_layers(self, key: Key) -> frozenset[str]:
        """그 사실의 근거를 잎까지 풀었을 때 잎이 있는 층들(ONTO 포함). 추론 그래프에 없는 사실이면 빈 것."""
        return self._leaves(key, frozenset())[0]

    def _leaves(self, key: Key, path: frozenset) -> tuple[frozenset[str], bool]:
        """(잎의 층들, 다 풀었는가). 근거가 지나온 사실로 되돌아오면 거기서 끊는다 — 끊긴 길을 거쳐 얻은 것은 그 사실의 답으로 적어 두지 않는다
        (되돌아간 쪽의 잎이 빠져 있어서, 적어 두면 뒤에 그 사실을 물을 때 「LLM 에 기대지 않는다」 로 잘못 답할 수 있다)."""
        if key in self._leaf:
            return self._leaf[key], True
        if key not in self.rows:
            return frozenset(), True
        if key in path:
            return frozenset(), False
        out: set[str] = set()
        whole = True
        for model, prem in self.rows[key][1]:
            layer = self.layer(model, prem)
            if layer == "INF":
                got, ok = self._leaves(prem, path | {key})
                out |= got
                whole = whole and ok
            else:
                out.add(layer)
        if whole or not path:            # 처음 물은 사실은 되돌아온 길의 잎까지 모두 모았다
            self._leaf[key] = frozenset(out)
        return frozenset(out), whole

    def tree(self, key: Key, layer: str = "INF", _path: frozenset = frozenset()) -> dict:
        """근거의 나무 — {s, p, o, layer, rule?, premises?}. 잎은 적힌 사실이다."""
        node = {"s": self.name(key[0]), "p": self.name(key[1]), "o": self.name(key[2]), "layer": layer}
        if layer == "INF" and key in self.rows and key not in _path:
            rule, prems = self.rows[key]
            node["rule"] = rule
            node["premises"] = [self.tree(k, self.layer(m, k), _path | {key}) for m, k in prems]
        return node

    def loops(self) -> int:
        """근거가 지나온 사실로 되돌아오는 자리의 수 — DB 가 적는 근거에서는 본 적이 없다(0 이어야 정상)."""
        seen: dict[Key, bool] = {}               # False = 푸는 중(지나온 길 위), True = 다 풀었다
        n = 0
        for root in self.rows:
            if root in seen:
                continue
            seen[root] = False
            stack = [(root, iter(self.rows[root][1]))]
            while stack:
                key, prems = stack[-1]
                for model, prem in prems:
                    if self.layer(model, prem) != "INF":
                        continue
                    if prem not in seen:
                        seen[prem] = False
                        stack.append((prem, iter(self.rows[prem][1])))
                        break
                    if not seen[prem]:
                        n += 1
                else:
                    seen[key] = True
                    stack.pop()
        return n

    def unresolved(self) -> list[Key]:
        """근거가 쓴 사실 가운데 추론 그래프에도 층 그래프에도 없는 것 — 비어 있어야 한다."""
        return sorted({k for _, prems in self.rows.values() for m, k in prems if self.layer(m, k) == "?"})

    def rules(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for rule, _ in {id(v): v for v in self.rows.values()}.values():      # 값 번호가 둘인 줄(끝 노드의 정규형)은 한 근거를 두 자리에 둔다
            out[rule] = out.get(rule, 0) + 1
        return dict(sorted(out.items(), key=lambda kv: -kv[1]))


async def load_proofs(conn, sp: Space) -> Proofs:
    """추론 뷰의 `EXPLAIN`(= `그래프번호_주어_술어_목적어 … : 규칙이름`, 16진)을 모두 읽어 푼다. 추론이 보는 층에 적힌 사실의 자리도 함께 읽는다."""
    ex = await _existing(conn, sp)
    if ex["inferred"] is None:
        raise DiError(f"{sp.label} 묶음의 추론 그래프가 없습니다.")
    layer_of = {ex["graphs"][sp.graph(k)]: k for k in GRAPH_LAYERS if sp.graph(k) in ex["graphs"]}
    cols = "start_node_id, p_value_id, end_node_id, canon_end_node_id"
    views = [_view("RDFI", sp.inf)]
    rows: dict[Key, tuple[str, list[tuple[int, Key]]]] = {}
    for s, p, o, canon, model, explain in await _bulk(conn, f"SELECT {cols}, model_id, explain FROM {views[0]}"):
        layer_of[int(model)] = "INF"
        body, _, rule = (explain or "").partition(":")
        prems = []
        for tok in _TOKEN.findall(body):
            m, a, b, c = (int(h, 16) for h in tok.split("_"))
            prems.append((m, (a, b, c)))
        item = (rule.strip(), prems)
        rows[(int(s), int(p), int(o))] = item
        rows[(int(s), int(p), int(canon))] = item
    written: dict[Key, str] = {}
    for layer in reversed(("ONTO", *O.INFER_LAYERS)):       # 겹치면 어휘 > 구조 > 관계(규칙) > 관계(LLM) — 규칙이 뽑은 사실이 LLM 의 것보다 먼저다
        if sp.graph(layer) in ex["graphs"]:
            views.append(_view("RDFM", sp.graph(layer)))
            for s, p, o, canon in await _bulk(conn, f"SELECT {cols} FROM {views[-1]}"):
                written[(int(s), int(p), int(o))] = written[(int(s), int(p), int(canon))] = layer
    # 값의 이름 — 추론 그래프와 추론이 보는 층에 나오는 값 전부를 질의 하나로(근거가 쓴 사실은 모두 그 안에 있다)
    used = " UNION ALL ".join(f"SELECT {c} FROM {v}" for v in views for c in cols.split(", "))
    names = {int(i): n for i, n in await _bulk(conn, f"SELECT value_id, value_name FROM {VALUES} WHERE value_id IN ({used})")}
    return Proofs(layer_of, rows, names, sp.ns, written)


@dataclass(frozen=True)
class Edge:
    """한 단계 관계 하나 — src 가 dst 에 기댄다. 이름은 짧은 이름(`d:R01_a31`), rel 은 어휘 이름(`basedOn`)."""
    src: str
    rel: str
    dst: str
    origin: str          # REL · LLM(적힌 층) · INF(추론이 만든 것)
    via_llm: bool        # LLM 이 뽑은 사실에 기대는가 — INF 는 DB 가 적어 둔 근거의 잎으로 정한다
    rule: str = ""       # INF 면 근거의 규칙 이름


async def edges(conn, sp: Space, proofs: Proofs | None = None) -> tuple[list[Edge], list[tuple[str, str]]]:
    """한 단계 관계(가장 잔 이름 — 스스로 기대는 것 아홉 + 윗단위에서 물려받은 것 셋)와 부분-전체(자식, 부모). 경로를 푸는 재료다(설계 5.4).

    via_llm 은 **틀린 쪽으로 기울지 않는다**: False 면 근거의 잎이 모두 규칙 층이다. True 는 DB 가 적은 근거 하나가 LLM 층을 지난다는 뜻이라,
    같은 관계에 규칙만의 길이 따로 있어도 True 일 수 있다(드물다 — 한 조문의 두 요건이 같은 조문의 요건을 하나는 규칙으로, 하나는 LLM 으로 받을 때).
    """
    proofs = proofs or await load_proofs(conn, sp)
    leaf = {O.VOCAB_NS + r: r for r in O.EDGE_RELS}
    binds = {f"p{k}": iri for k, iri in enumerate(leaf)}
    cond = f"p IN ({', '.join(':' + b for b in binds)})"
    found: dict[tuple[str, str, str], Edge] = {}

    def put(e: Edge) -> None:
        old = found.get((e.src, e.rel, e.dst))
        if old is None or (old.via_llm and not e.via_llm):       # 규칙만의 길이 있으면 그것이 이긴다
            found[(e.src, e.rel, e.dst)] = e

    for layer in ("REL", "LLM"):
        for s, p, o in await _bulk(conn, f"SELECT s, p, o FROM ({rdf.triple_sql(_view('RDFM', sp.graph(layer)))}) WHERE {cond}", binds):
            put(Edge(O.short(s, sp.ns), leaf[p], O.short(o, sp.ns), layer, layer == "LLM"))
    for s, p, o in await _bulk(conn, f"SELECT s, p, o FROM ({rdf.triple_sql(_view('RDFI', sp.inf))}) WHERE {cond}", binds):
        key = proofs.key(s, p, o)
        layers = proofs.leaf_layers(key) if key else frozenset()
        if not layers or "?" in layers:          # 풀지 못한 근거는 LLM 에 기대는 것으로 친다 — 「기대지 않는다」 가 틀리면 안 된다
            logger.warning("[di] 추론이 만든 관계의 근거를 끝까지 풀지 못했다: %s %s %s", O.short(s, sp.ns), leaf[p], O.short(o, sp.ns))
        put(Edge(O.short(s, sp.ns), leaf[p], O.short(o, sp.ns), "INF", "LLM" in layers or "?" in layers or not layers,
                 proofs.rows[key][0] if key in proofs.rows else ""))
    parts: dict[tuple[str, str], None] = {}
    for layer in ("STR", "CHG"):
        for s, o in await _bulk(conn, f"SELECT s, o FROM ({rdf.triple_sql(_view('RDFM', sp.graph(layer)))}) WHERE p = :p", {"p": O.VOCAB_NS + "partOf"}):
            parts[(O.short(s, sp.ns), O.short(o, sp.ns))] = None
    return sorted(found.values(), key=lambda e: (e.src, e.rel, e.dst)), sorted(parts)
