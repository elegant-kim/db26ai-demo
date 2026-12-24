"""
④ Property Graph — OCI 환경을 그래프로 (2026-11-28, 옛 SH 기반 SALES_GRAPH 화면을 대체).

데이터는 표 6개(ENV_RUN·ENV_PROJECT·ENV_RESOURCE·ENV_RELATION·ENV_CHANGE·ENV_FINDING)와 그래프 ENV_GRAPH 다.
계약의 정본은 oci-ksh-infra 의 `sql/07a_ocienv_schema.sql` — 이 앱은 **읽기만** 한다.

출처(source) 둘:
  sample — 앱 스키마의 같은 이름 표(가상 회사, `scripts/seed_env_sample.py`). 항상 있다. 그래프 생성/삭제 시연도 여기서만.
  real   — 설정 `ENV_SCHEMA`(예: OCIENV)의 표. 비어 있거나 권한이 없으면 꺼진다(= 탭의 "실제 환경" 켜고 끄기).

규칙:
- 스키마 이름은 코드에 적지 않는다 — sample 은 접두어 없이, real 은 설정값을 식별자 검사 후 붙인다.
- 화면에 나가는 노드 id 는 OCID 의 SHA1 앞 12자다. OCID 를 가려도(시연 모드) 펼치기가 되고,
  rel_id·finding_id 처럼 수집 때마다 바뀌는 값에 기대지 않는다.
- 가림(mask)은 서버에서 한다 — OCID·IP·이메일. `ENV_MASK=lock` 이면 실제 환경은 화면에서 풀 수 없다.
- 탐색 한 번 = SQL/PGQ 한 문장. 실행한 문장을 응답에 싣는다(이 탭이 보여 주려는 것이 그것이다).
"""
from __future__ import annotations

import hashlib
import json
import logging
import pathlib
import re
import time
import uuid

from app.config import settings
from app.redact import redact

logger = logging.getLogger(__name__)

HIDDEN_REL = "IN_COMPARTMENT"          # 계약 07-1: 그래프 화면에서 기본으로 숨긴다(모든 리소스가 컴파트먼트로 이어져 그림이 뭉친다)
MAX_HOPS = 3
LIMIT_RESOURCES = 3000         # 리소스 목록 · 전체 펼치기의 상한
LIMIT_CHANGES = 2000           # 변경 내역의 상한
_IDENT = re.compile(r"^[A-Za-z][A-Za-z0-9_$#]{0,127}$")
_NODE_ID = re.compile(r"^[0-9a-f]{12}$")
_PROJECT_ID = re.compile(r"^p:[A-Za-z0-9_.\-]{1,40}$")
GRAPH_SQL_FILE = pathlib.Path(__file__).resolve().parent.parent / "sql" / "seed" / "env_sample" / "03_graph.sql"


class EnvError(Exception):
    """화면에 그대로 보여 줄 수 있는 오류(잘못된 출처·id 등)."""


# ── 출처 ─────────────────────────────────────────────────────────

def real_schema() -> str:
    s = (settings.ENV_SCHEMA or "").strip()
    return s if _IDENT.match(s) else ""


def prefix(source: str) -> str:
    """표·그래프 이름 앞에 붙일 접두어 — sample 은 빈 문자열(접속 계정의 표)."""
    if source == "sample":
        return ""
    if source == "real":
        s = real_schema()
        if not s:
            raise EnvError("실제 환경이 꺼져 있습니다 — 설정 ENV_SCHEMA 가 비어 있습니다.")
        return f"{s}."
    raise EnvError(f"알 수 없는 출처: {source}")


def mask_mode() -> str:
    m = (settings.ENV_MASK or "on").strip().lower()
    return m if m in ("lock", "on", "off") else "on"


def effective_mask(source: str, requested: bool | None) -> bool:
    """가림 여부 — 실제 환경은 기본 가림, lock 이면 요청과 무관하게 가린다. 샘플은 기본으로 안 가린다(가짜 값)."""
    if source == "real":
        mode = mask_mode()
        if mode == "lock":
            return True
        if requested is None:
            return mode == "on"
    return bool(requested)


async def _probe(pool, source: str) -> tuple[bool, str]:
    try:
        t = prefix(source)
        async with pool.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.execute(f"SELECT COUNT(*) FROM {t}env_resource")
                n = (await cur.fetchone())[0]
        return True, f"리소스 {n}개"
    except EnvError as e:
        return False, str(e)
    except Exception as e:
        msg = redact(str(e)).splitlines()[0]
        logger.warning("env source %s 확인 실패: %s", source, msg)
        if "ORA-00942" in msg:
            return False, "표가 아직 없습니다(ORA-00942) — 샘플은 scripts/seed_env_sample.py, 실제 환경은 데이터 쪽 셋업이 먼저입니다."
        return False, msg


async def meta(pool) -> dict:
    s_ok, s_note = await _probe(pool, "sample")
    r_ok, r_note = await _probe(pool, "real")
    mode = mask_mode()
    return {
        "sources": [
            {"id": "sample", "label": "샘플 환경", "available": s_ok, "note": s_note, "desc": "가상의 회사 환경 — OCID·IP 는 가짜"},
            {"id": "real", "label": "실제 환경", "available": r_ok, "note": r_note, "desc": "수집된 OCI 리소스 — 읽기 전용", "configured": bool(real_schema())},
        ],
        "default_source": "sample",
        "mask": {"mode": mode, "locked": mode == "lock", "real_default": mode != "off"},
        "hidden_rel": HIDDEN_REL,
        "max_hops": MAX_HOPS,
    }


# ── 가림 ─────────────────────────────────────────────────────────

_RE_OCID = re.compile(r"ocid1\.[a-z0-9_-]+\.[a-z0-9]+\.[a-z0-9-]*\.[a-z0-9.]+", re.IGNORECASE)      # 직접 쓴 SQL 의 UPPER(ocid) 도 가린다
_RE_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_RE_IPV4 = re.compile(r"\b(\d{1,3})\.\d{1,3}\.\d{1,3}\.\d{1,3}\b")


def mask_ocid(s: str | None) -> str | None:
    """OCID 는 종류·영역·리전까지만 남기고 나머지를 가린다(끝 4자는 구분용).

    `ocid1.<종류>.<영역>.<리전>.<고유부>` 가 기본이지만 Vault·키·VCN 쪽은 고유부 앞에 조각이 하나 더 있다
    (`….ap-seoul-1.<13자>.<고유부>`) — 그 조각도 식별자라 같이 가린다(2026-11-28 실제 데이터로 확인, 처음엔 새고 있었다).
    """
    if not s:
        return s
    if "." not in s:
        return "••••"
    parts = s.split(".")
    tail = parts[-1]
    head = parts[:4] if parts[0].lower() == "ocid1" and len(parts) >= 5 else parts[:-1]
    return f"{'.'.join(head)}.••••{tail[-4:] if len(tail) > 8 else ''}"


def mask_text(s):
    if not isinstance(s, str) or not s:
        return s
    s = _RE_OCID.sub(lambda m: mask_ocid(m.group(0)), s)
    s = _RE_EMAIL.sub("•••@•••", s)
    return _RE_IPV4.sub(lambda m: f"{m.group(1)}.x.x.x", s)


def mask_any(v):
    """dict·list 를 따라 내려가며 문자열을 가린다(tags·details·changed_fields)."""
    if isinstance(v, dict):
        return {mask_text(k): mask_any(x) for k, x in v.items()}      # 키도 — JSON_OBJECT(KEY ocid …)
    if isinstance(v, list):
        return [mask_any(x) for x in v]
    return mask_text(v)


# ── 공통 ─────────────────────────────────────────────────────────

def node_id(ocid: str) -> str:
    return hashlib.sha1(ocid.encode("utf-8")).hexdigest()[:12]


def project_id(key: str) -> str:
    return f"p:{key}"


async def _fetch(pool, sql: str, binds: dict | None = None) -> tuple[list[str], list[dict], int]:
    start = time.time()
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(sql, binds or {})
            cols = [c[0] for c in cur.description]
            rows = [dict(zip(cols, r, strict=True)) for r in await cur.fetchall()]
    return cols, rows, int((time.time() - start) * 1000)


async def _resolve_ocid(pool, source: str, nid: str) -> str:
    """노드 id(해시 12자) → OCID. 표가 작아 한 번의 조회로 충분하다."""
    if not _NODE_ID.match(nid or ""):
        raise EnvError("잘못된 노드 id")
    t = prefix(source)
    _, rows, _ = await _fetch(pool, f"SELECT ocid FROM {t}env_resource WHERE LOWER(SUBSTR(RAWTOHEX(STANDARD_HASH(ocid, 'SHA1')), 1, 12)) = :h", {"h": nid})
    if not rows:
        raise EnvError("노드를 찾지 못했습니다 — 수집이 다시 돌아 사라졌을 수 있습니다.")
    return rows[0]["OCID"]


def managed_kind(managed_by: str | None) -> str:
    m = (managed_by or "").lower()
    if m.startswith("terraform:"):
        return "terraform"
    if m.startswith("orm:"):
        return "orm"
    return "system" if m == "system" else "manual"


TAG_KEYS = ("Purpose", "AutoStop", "ExpiryDate", "Owner")


def pick_tags(tags) -> dict:
    """defined 태그(네임스페이스 이름에 기대지 않는다) → freeform 순으로 Purpose·AutoStop·ExpiryDate·Owner 를 찾는다."""
    found: dict[str, str | None] = {k: None for k in TAG_KEYS}
    if not isinstance(tags, dict):
        return found
    defined = tags.get("defined") or tags.get("defined_tags") or tags.get("defined-tags") or {}
    freeform = tags.get("freeform") or tags.get("freeform_tags") or tags.get("freeform-tags") or {}
    spaces = [ns for ns in defined.values() if isinstance(ns, dict)] if isinstance(defined, dict) else []
    for k in TAG_KEYS:
        for ns in [*spaces, freeform if isinstance(freeform, dict) else {}]:
            if ns.get(k) not in (None, ""):
                found[k] = str(ns[k])
                break
    return found


NODE_COLS = ("ocid", "resource_type", "display_name", "compartment", "lifecycle_state", "project_key", "managed_by", "is_running")


def _cols(alias: str) -> str:
    return ", ".join(f"{alias}.{c} AS {c}" for c in NODE_COLS)


def _resource_node(row: dict, mask: bool) -> dict:
    """표·그래프 어느 쪽에서 온 행이든 같은 모양의 노드로."""
    r = {k.lower(): v for k, v in row.items()}
    ocid = r["ocid"]
    name = r.get("display_name") or "(이름 없음)"
    return {
        "id": node_id(ocid), "kind": "resource",
        "ocid": mask_ocid(ocid) if mask else ocid,
        # 이름에 OCID·IP 가 들어 있는 리소스가 있다(NAT 게이트웨이의 공인 IP, DNS 리졸버 — 2026-11-28 실제 데이터 3건)
        "name": mask_text(name) if mask else name, "type": r.get("resource_type"),
        "compartment": r.get("compartment"), "state": r.get("lifecycle_state"),
        "project": r.get("project_key"), "managed_by": r.get("managed_by"), "managed_kind": managed_kind(r.get("managed_by")),
        "running": bool(r.get("is_running")),
    }


def _project_node(key: str, name: str | None, count: int | None = None) -> dict:
    return {"id": project_id(key), "kind": "project", "name": name or key, "project": key, "type": "Project", "count": count}


def _rel_filter(alias: str, include_compartment: bool) -> str:
    return "" if include_compartment else f" AND {alias}.rel_type <> '{HIDDEN_REL}'"


def _sys_filter(alias: str, include_system: bool) -> str:
    return "" if include_system else f" AND {alias}.managed_by <> 'system'"


def _comp_filter(alias: str, include_compartment: bool) -> str:
    """컴파트먼트 노드 — IN_COMPARTMENT 관계를 숨길 때 같이 숨긴다(안 그러면 선 없는 외톨이 노드가 된다)."""
    return "" if include_compartment else f" AND {alias}.resource_type <> 'Compartment'"


# ── 현황 ─────────────────────────────────────────────────────────

async def overview(pool, source: str, mask: bool) -> dict:
    t = prefix(source)
    queries: list[dict] = []          # 화면의 숫자를 만든 질의 전부 — 문장의 글만(값은 bind)

    def q(label: str, text: str) -> str:
        queries.append({"label": label, "sql": text})
        return text

    _, runs, _ = await _fetch(pool, q("마지막 수집", f"""SELECT run_id, TO_CHAR(collected_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"') AS collected_at,
       scope_root, resource_count, note
FROM {t}env_run ORDER BY run_id DESC FETCH FIRST 2 ROWS ONLY"""))
    last = runs[0] if runs else None
    sql_projects = f"""SELECT p.project_key, p.name, p.description,
       COUNT(r.ocid) AS resources,
       COUNT(CASE WHEN r.is_running THEN 1 END) AS running,
       COUNT(CASE WHEN r.managed_by = 'manual' THEN 1 END) AS unmanaged
FROM {t}env_project p
LEFT JOIN {t}env_resource r ON r.project_key = p.project_key
GROUP BY p.project_key, p.name, p.description
ORDER BY resources DESC, p.project_key"""
    _, projects, elapsed = await _fetch(pool, q("프로젝트별", sql_projects))
    _, tot, _ = await _fetch(pool, q("합계", f"""SELECT COUNT(*) AS resources,
       COUNT(CASE WHEN is_running THEN 1 END) AS running,
       COUNT(CASE WHEN is_running AND resource_type = 'Instance' THEN 1 END) AS running_vm,
       COUNT(CASE WHEN is_running AND resource_type LIKE '%Database%' THEN 1 END) AS running_db,
       COUNT(CASE WHEN managed_by = 'manual' THEN 1 END) AS unmanaged,
       COUNT(CASE WHEN managed_by = 'system' THEN 1 END) AS auto_created,
       COUNT(DISTINCT resource_type) AS types
FROM {t}env_resource"""))
    _, rel, _ = await _fetch(pool, q("관계 종류별", f"SELECT rel_type, COUNT(*) AS n FROM {t}env_relation GROUP BY rel_type ORDER BY n DESC, rel_type"))
    _, findings, _ = await _fetch(pool, q("점검 결과", f"""SELECT f.rule_key, f.severity, f.message, r.ocid, r.display_name, r.resource_type, r.project_key
FROM {t}env_finding f JOIN {t}env_resource r ON r.ocid = f.ocid
ORDER BY CASE f.severity WHEN 'WARN' THEN 0 ELSE 1 END, f.rule_key, r.display_name"""))
    changes: list[dict] = []
    if last:
        _, changes, _ = await _fetch(pool, q("마지막 수집의 변경", f"SELECT change_type, COUNT(*) AS n FROM {t}env_change WHERE run_id = :r GROUP BY change_type"),
                                     {"r": last["RUN_ID"]})
    by_rule: dict[str, int] = {}
    for f in findings:
        by_rule[f["RULE_KEY"]] = by_rule.get(f["RULE_KEY"], 0) + 1
    m = mask_text if mask else (lambda x: x)
    return {
        "source": source, "masked": mask,
        "run": None if not last else {"run_id": last["RUN_ID"], "collected_at": last["COLLECTED_AT"], "scope_root": last["SCOPE_ROOT"],
                                       "resource_count": last["RESOURCE_COUNT"], "note": m(last["NOTE"]), "runs": len(runs)},
        "totals": {k.lower(): v for k, v in (tot[0] if tot else {}).items()},
        "relations": {"total": sum(x["N"] for x in rel), "by_type": [{"rel_type": x["REL_TYPE"], "count": x["N"]} for x in rel]},
        "projects": [{"project_key": p["PROJECT_KEY"], "name": p["NAME"], "description": m(p["DESCRIPTION"]), "resources": p["RESOURCES"],
                      "running": p["RUNNING"], "unmanaged": p["UNMANAGED"]} for p in projects],
        "findings": {"total": len(findings), "warn": sum(1 for f in findings if f["SEVERITY"] == "WARN"), "by_rule": by_rule,
                     "items": [{"rule_key": f["RULE_KEY"], "severity": f["SEVERITY"], "message": m(f["MESSAGE"]), "node_id": node_id(f["OCID"]),
                                "name": m(f["DISPLAY_NAME"]), "type": f["RESOURCE_TYPE"], "project": f["PROJECT_KEY"]} for f in findings]},
        "changes": {c["CHANGE_TYPE"]: c["N"] for c in changes},
        "sql_executed": sql_projects, "queries": queries, "elapsed_ms": elapsed,
    }


async def resources(pool, source: str, mask: bool) -> dict:
    """리소스 전체 — 필터는 화면에서 한다(수백 행 규모). 태그 4종과 누락, 점검 규칙을 같이 싣는다."""
    t = prefix(source)
    sql = f"""SELECT r.ocid, r.resource_type, r.display_name, r.compartment, r.lifecycle_state,
       TO_CHAR(r.time_created AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"') AS time_created,
       r.project_key, p.name AS project_name, r.managed_by, r.is_running, r.tags, r.details
FROM {t}env_resource r JOIN {t}env_project p ON p.project_key = r.project_key
ORDER BY r.project_key, r.compartment, r.resource_type, r.display_name
FETCH FIRST {LIMIT_RESOURCES} ROWS ONLY"""
    _, rows, elapsed = await _fetch(pool, sql)
    sql_findings = f"SELECT ocid, rule_key, severity FROM {t}env_finding"
    _, frows, _ = await _fetch(pool, sql_findings)
    by_ocid: dict[str, list[dict]] = {}
    for f in frows:
        by_ocid.setdefault(f["OCID"], []).append({"rule_key": f["RULE_KEY"], "severity": f["SEVERITY"]})
    items = []
    for r in rows:
        n = _resource_node(r, mask)
        tg = pick_tags(r["TAGS"])
        fnd = by_ocid.get(r["OCID"], [])
        n.update({
            "project_name": r["PROJECT_NAME"], "created": r["TIME_CREATED"],
            "tags": {"purpose": tg["Purpose"], "auto_stop": tg["AutoStop"], "expiry": tg["ExpiryDate"], "owner": mask_text(tg["Owner"]) if mask else tg["Owner"]},
            # 누락 판정은 수집 쪽 점검(NO_PURPOSE)을 따른다 — 태그를 달 수 없는 종류(자동 생성 등)를 아는 것은 그쪽이고,
            # 화면이 따로 세면 「점검 결과」 의 건수와 어긋난다(실제 데이터: 화면 계산 30 대 점검 21)
            "missing_tags": ["Purpose"] if any(f["rule_key"] == "NO_PURPOSE" for f in fnd) else [],
            "details": mask_any(r["DETAILS"]) if mask else r["DETAILS"],
            "findings": fnd,
        })
        items.append(n)
    return {"source": source, "masked": mask, "items": items, "count": len(items), "limit": LIMIT_RESOURCES, "truncated": len(rows) >= LIMIT_RESOURCES,
            "sql_executed": sql, "queries": [{"label": "리소스 목록", "sql": sql}, {"label": "리소스별 점검 결과", "sql": sql_findings}], "elapsed_ms": elapsed}


# ── 변경 이력 ────────────────────────────────────────────────────

def _json(v):
    """JSON 컬럼 — JSON 형이면 dict/list 로, 문자열로 저장됐으면 str 로 온다."""
    if isinstance(v, str):
        try:
            return json.loads(v)
        except ValueError:
            return v
    return v


def change_fields(changed, mask: bool) -> list[dict]:
    """changed_fields → [{field, before, after}]. 수집기는 `{항목: {before, after}}` 로 쓰고 태그·details 는 `tags.<키>` 처럼 펼친다.

    값에 IP(whitelisted_ips)·OCID(서브넷 id)·이메일(Oracle-Tags.CreatedBy)이 들어가므로 가림을 켜면 항목 이름까지 가린다.
    """
    changed = _json(changed)
    if not isinstance(changed, dict):
        return []
    out = []
    for k in sorted(changed):
        v = changed[k]
        before, after = (v.get("before"), v.get("after")) if isinstance(v, dict) and ("before" in v or "after" in v) else (None, v)
        if mask:
            k, before, after = mask_text(k), mask_any(before), mask_any(after)
        out.append({"field": k, "before": before, "after": after})
    return out


async def changes(pool, source: str, mask: bool) -> dict:
    """수집 회차별 생김·바뀜·지워짐(ENV_CHANGE). 요청서 화면 4.

    ENV_CHANGE 에는 FK 가 없어 지워진 리소스도 남는다 — 지금 있는 리소스만 node_id 를 주어 그래프로 이어 준다.
    0행이어도 회차 표는 나온다(실제 환경은 주 1회 수집, 두 번째 수집부터 쌓인다).
    """
    t = prefix(source)
    sql_runs = f"""SELECT r.run_id, TO_CHAR(r.collected_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"') AS collected_at,
       r.scope_root, r.resource_count, r.note,
       COUNT(CASE WHEN c.change_type = 'CREATED' THEN 1 END) AS created,
       COUNT(CASE WHEN c.change_type = 'UPDATED' THEN 1 END) AS updated,
       COUNT(CASE WHEN c.change_type = 'DELETED' THEN 1 END) AS deleted
FROM {t}env_run r LEFT JOIN {t}env_change c ON c.run_id = r.run_id
GROUP BY r.run_id, r.collected_at, r.scope_root, r.resource_count, r.note
ORDER BY r.run_id DESC"""
    _, runs, _ = await _fetch(pool, sql_runs)
    sql = f"""SELECT c.run_id, c.change_type, c.resource_type, c.display_name, c.ocid, c.changed_fields,
       r.project_key, p.name AS project_name, CASE WHEN r.ocid IS NULL THEN 0 ELSE 1 END AS still_exists
FROM {t}env_change c
LEFT JOIN {t}env_resource r ON r.ocid = c.ocid
LEFT JOIN {t}env_project p ON p.project_key = r.project_key
ORDER BY c.run_id DESC, CASE c.change_type WHEN 'DELETED' THEN 0 WHEN 'CREATED' THEN 1 ELSE 2 END, c.resource_type, c.display_name
FETCH FIRST {LIMIT_CHANGES} ROWS ONLY"""
    _, rows, elapsed = await _fetch(pool, sql)
    m = mask_text if mask else (lambda x: x)
    items, totals = [], {"CREATED": 0, "UPDATED": 0, "DELETED": 0}
    for c in rows:
        ocid = c["OCID"] or ""
        totals[c["CHANGE_TYPE"]] = totals.get(c["CHANGE_TYPE"], 0) + 1
        items.append({
            "run_id": c["RUN_ID"], "change_type": c["CHANGE_TYPE"], "type": c["RESOURCE_TYPE"],
            "name": m(c["DISPLAY_NAME"] or "(이름 없음)"), "ocid": (mask_ocid(ocid) if mask else ocid) or None,
            "node_id": node_id(ocid) if ocid and c["STILL_EXISTS"] else None,
            "project": c["PROJECT_KEY"], "project_name": c["PROJECT_NAME"],
            "fields": change_fields(c["CHANGED_FIELDS"], mask),
        })
    return {
        "source": source, "masked": mask,
        "runs": [{"run_id": r["RUN_ID"], "collected_at": r["COLLECTED_AT"], "scope_root": r["SCOPE_ROOT"], "resource_count": r["RESOURCE_COUNT"],
                  "note": m(r["NOTE"]), "created": r["CREATED"], "updated": r["UPDATED"], "deleted": r["DELETED"]} for r in runs],
        "items": items, "totals": totals, "count": len(items), "limit": LIMIT_CHANGES, "truncated": len(rows) >= LIMIT_CHANGES,
        "sql_executed": sql, "queries": [{"label": "수집 회차", "sql": sql_runs}, {"label": "변경 내역", "sql": sql}], "elapsed_ms": elapsed,
    }


# ── 그래프 탐색 ──────────────────────────────────────────────────

async def graph_seed(pool, source: str) -> dict:
    """시작 화면 — 프로젝트 노드만. 리소스 수는 belongs_to 간선을 세어 얻는다."""
    t = prefix(source)
    sql = f"""SELECT project_key, name, COUNT(ocid) AS resources
FROM GRAPH_TABLE ({t}env_graph
    MATCH (p IS project) <-[IS belongs_to]- (r IS oci_resource)
    COLUMNS (p.project_key AS project_key, p.name AS name, r.ocid AS ocid)
)
GROUP BY project_key, name
ORDER BY resources DESC, project_key"""
    _, rows, elapsed = await _fetch(pool, sql)
    return {"source": source, "nodes": [_project_node(r["PROJECT_KEY"], r["NAME"], r["RESOURCES"]) for r in rows], "edges": [],
            "sql_executed": sql, "elapsed_ms": elapsed}


async def _detail(pool, source: str, ocid: str, mask: bool) -> dict:
    t = prefix(source)
    _, rows, _ = await _fetch(pool, f"""SELECT r.ocid, r.resource_type, r.display_name, r.compartment, r.lifecycle_state, r.project_key, r.managed_by, r.is_running,
       TO_CHAR(r.time_created AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"') AS time_created, r.tags, r.details
FROM {t}env_resource r WHERE r.ocid = :o""", {"o": ocid})
    if not rows:
        raise EnvError("노드를 찾지 못했습니다.")
    r = rows[0]
    n = _resource_node(r, mask)
    tg = pick_tags(r["TAGS"])
    _, f, _ = await _fetch(pool, f"SELECT rule_key, severity, message FROM {t}env_finding WHERE ocid = :o ORDER BY severity DESC, rule_key", {"o": ocid})
    n.update({"created": r["TIME_CREATED"],
              "tags": {"purpose": tg["Purpose"], "auto_stop": tg["AutoStop"], "expiry": tg["ExpiryDate"], "owner": mask_text(tg["Owner"]) if mask else tg["Owner"]},
              "details": mask_any(r["DETAILS"]) if mask else r["DETAILS"],
              "findings": [{"rule_key": x["RULE_KEY"], "severity": x["SEVERITY"], "message": mask_text(x["MESSAGE"]) if mask else x["MESSAGE"]} for x in f]})
    return n


async def graph_expand(pool, source: str, nid: str, mask: bool, include_system: bool = False, include_compartment: bool = False) -> dict:
    """노드 하나를 펼친다 — 프로젝트면 소속 리소스, 리소스면 나가는·들어오는 관계의 이웃 + 소속 프로젝트."""
    t = prefix(source)
    if _PROJECT_ID.match(nid or ""):
        key = nid[2:]
        # 프로젝트 `system` 을 직접 펼칠 때는 자동 생성 리소스가 곧 그 내용이라 숨기지 않는다
        sysf = ("" if key == "system" else _sys_filter("r", include_system)) + _comp_filter("r", include_compartment)
        sql = f"""SELECT {", ".join(NODE_COLS)}, name
FROM GRAPH_TABLE ({t}env_graph
    MATCH (r IS oci_resource) -[IS belongs_to]-> (p IS project)
    WHERE p.project_key = :project_key{sysf}
    COLUMNS ({_cols("r")}, p.name AS name)
)
ORDER BY resource_type, display_name"""
        _, rows, elapsed = await _fetch(pool, sql, {"project_key": key})
        nodes = [_resource_node(r, mask) for r in rows]
        center = _project_node(key, rows[0]["NAME"] if rows else key, len(rows))
        edges = [{"source": n["id"], "target": center["id"], "type": "BELONGS_TO", "kind": "belongs_to"} for n in nodes]
        return {"source": source, "masked": mask, "center": center, "nodes": nodes, "edges": edges,
                "sql_executed": sql, "binds": {"project_key": key}, "elapsed_ms": elapsed}

    ocid = await _resolve_ocid(pool, source, nid)
    relf, sysf = _rel_filter("e", include_compartment), _sys_filter("b", include_system)
    cols = f"e.rel_type AS rel_type, e.rel_source AS rel_source, e.note AS note, {_cols('b')}"
    sel = f"rel_type, rel_source, note, {', '.join(NODE_COLS)}"
    sql = f"""SELECT 'OUT' AS direction, {sel}
FROM GRAPH_TABLE ({t}env_graph
    MATCH (a IS oci_resource) -[e IS relates]-> (b IS oci_resource)
    WHERE a.ocid = :ocid{relf}{sysf}
    COLUMNS ({cols})
)
UNION ALL
SELECT 'IN' AS direction, {sel}
FROM GRAPH_TABLE ({t}env_graph
    MATCH (a IS oci_resource) <-[e IS relates]- (b IS oci_resource)
    WHERE a.ocid = :ocid{relf}{sysf}
    COLUMNS ({cols})
)
ORDER BY direction DESC, rel_type, display_name"""
    _, rows, elapsed = await _fetch(pool, sql, {"ocid": ocid})
    center = await _detail(pool, source, ocid, mask)
    nodes, edges, neighbors = {}, [], []
    for r in rows:
        n = _resource_node(r, mask)
        nodes[n["id"]] = n
        out = r["DIRECTION"] == "OUT"
        edge = {"source": center["id"] if out else n["id"], "target": n["id"] if out else center["id"], "type": r["REL_TYPE"],
                "rel_source": r["REL_SOURCE"], "note": mask_text(r["NOTE"]) if mask else r["NOTE"], "kind": "relates"}
        edges.append(edge)
        neighbors.append({"direction": r["DIRECTION"], "rel_type": r["REL_TYPE"], "rel_source": r["REL_SOURCE"], "note": edge["note"],
                          "id": n["id"], "name": n["name"], "type": n["type"], "project": n["project"], "running": n["running"]})
    _, prow, _ = await _fetch(pool, f"SELECT project_key, name FROM {t}env_project WHERE project_key = :k", {"k": center["project"]})
    pnode = _project_node(center["project"], prow[0]["NAME"] if prow else center["project"])
    edges.append({"source": center["id"], "target": pnode["id"], "type": "BELONGS_TO", "kind": "belongs_to"})
    return {"source": source, "masked": mask, "center": center, "nodes": [*nodes.values(), pnode], "edges": edges, "neighbors": neighbors,
            "sql_executed": sql, "binds": {"ocid": center["ocid"]}, "elapsed_ms": elapsed}


async def _all_edges(pool, source: str, mask: bool, include_compartment: bool) -> list[dict]:
    t = prefix(source)
    _, rows, _ = await _fetch(pool, f"""SELECT src, dst, rel_type, rel_source, note
FROM GRAPH_TABLE ({t}env_graph
    MATCH (a IS oci_resource) -[e IS relates]-> (b IS oci_resource)
    WHERE 1 = 1{_rel_filter("e", include_compartment)}
    COLUMNS (a.ocid AS src, b.ocid AS dst, e.rel_type AS rel_type, e.rel_source AS rel_source, e.note AS note)
)""")
    return [{"source": node_id(r["SRC"]), "target": node_id(r["DST"]), "type": r["REL_TYPE"], "rel_source": r["REL_SOURCE"],
             "note": mask_text(r["NOTE"]) if mask else r["NOTE"], "kind": "relates"} for r in rows]


async def graph_impact(pool, source: str, nid: str, mask: bool, hops: int = 2, direction: str = "in", include_system: bool = False) -> dict:
    """영향 범위 — 고른 노드에 **기대는**(in) 또는 고른 노드가 **기대는**(out) 리소스를 hops 단계까지.

    간선은 "기대는 쪽 → 기댐을 받는 쪽" 이라(서브넷 → VCN, VM → DB), 무엇을 지우면 무엇이 영향받는지는 들어오는 방향이다.
    거리는 경로의 간선 수(COUNT) 중 최소. 프로젝트를 고르면 그 프로젝트 리소스에 기대는 **다른 프로젝트** 리소스다.
    """
    hops = max(1, min(int(hops or 2), MAX_HOPS))
    direction = "out" if direction == "out" else "in"
    t = prefix(source)
    step = f"-[e IS relates WHERE e.rel_type <> '{HIDDEN_REL}']->{{1,{hops}}}"
    sel = ", ".join(NODE_COLS)
    sysf = _sys_filter("x", include_system)
    if _PROJECT_ID.match(nid or ""):
        key = nid[2:]
        match = (f"(x IS oci_resource) {step} (r IS oci_resource) -[IS belongs_to]-> (p IS project)" if direction == "in"
                 else f"(p IS project) <-[IS belongs_to]- (r IS oci_resource) {step} (x IS oci_resource)")
        sql = f"""SELECT {sel}, MIN(hops) AS hops
FROM GRAPH_TABLE ({t}env_graph
    MATCH {match}
    WHERE p.project_key = :project_key AND x.project_key <> :project_key{sysf}
    COLUMNS ({_cols("x")}, COUNT(e.rel_type) AS hops)
)
GROUP BY {sel}
ORDER BY hops, display_name"""
        binds, shown = {"project_key": key}, {"project_key": key}
        _, own, _ = await _fetch(pool, f"SELECT {sel} FROM {t}env_resource WHERE project_key = :k", {"k": key})
        origin = [_resource_node(r, mask) for r in own]
        center = _project_node(key, key, len(own))
    else:
        ocid = await _resolve_ocid(pool, source, nid)
        match = (f"(x IS oci_resource) {step} (a IS oci_resource)" if direction == "in" else f"(a IS oci_resource) {step} (x IS oci_resource)")
        sql = f"""SELECT {sel}, MIN(hops) AS hops
FROM GRAPH_TABLE ({t}env_graph
    MATCH {match}
    WHERE a.ocid = :ocid AND x.ocid <> :ocid{sysf}
    COLUMNS ({_cols("x")}, COUNT(e.rel_type) AS hops)
)
GROUP BY {sel}
ORDER BY hops, display_name"""
        binds = {"ocid": ocid}
        center = await _detail(pool, source, ocid, mask)
        shown = {"ocid": center["ocid"]}
        origin = [center]
    _, rows, elapsed = await _fetch(pool, sql, binds)
    nodes = []
    for r in rows:
        n = _resource_node(r, mask)
        n["hops"] = int(r["HOPS"])
        nodes.append(n)
    keep = {n["id"] for n in nodes} | {n["id"] for n in origin}
    edges = [e for e in await _all_edges(pool, source, mask, False) if e["source"] in keep and e["target"] in keep]
    return {"source": source, "masked": mask, "center": center, "origin": origin, "nodes": nodes, "edges": edges, "hops": hops, "direction": direction,
            "sql_executed": sql, "binds": shown, "elapsed_ms": elapsed}


async def graph_full(pool, source: str, mask: bool, include_system: bool = False, include_compartment: bool = False) -> dict:
    """전체 펼치기 — 프로젝트·리소스 전부와 관계 전부."""
    t = prefix(source)
    sql = f"""SELECT {", ".join(NODE_COLS)}, name
FROM GRAPH_TABLE ({t}env_graph
    MATCH (r IS oci_resource) -[IS belongs_to]-> (p IS project)
    WHERE 1 = 1{_sys_filter("r", include_system)}{_comp_filter("r", include_compartment)}
    COLUMNS ({_cols("r")}, p.name AS name)
)
ORDER BY project_key, resource_type, display_name
FETCH FIRST {LIMIT_RESOURCES} ROWS ONLY"""
    _, rows, elapsed = await _fetch(pool, sql)
    nodes = [_resource_node(r, mask) for r in rows]
    projects: dict[str, dict] = {}
    for r in rows:
        p = projects.setdefault(r["PROJECT_KEY"], _project_node(r["PROJECT_KEY"], r["NAME"], 0))
        p["count"] += 1
    keep = {n["id"] for n in nodes}
    edges = [e for e in await _all_edges(pool, source, mask, include_compartment) if e["source"] in keep and e["target"] in keep]
    edges += [{"source": n["id"], "target": project_id(n["project"]), "type": "BELONGS_TO", "kind": "belongs_to"} for n in nodes]
    return {"source": source, "masked": mask, "nodes": [*projects.values(), *nodes], "edges": edges, "sql_executed": sql, "elapsed_ms": elapsed,
            "limit": LIMIT_RESOURCES, "truncated": len(rows) >= LIMIT_RESOURCES}


# ── SQL/PGQ — 같은 질문을 JOIN 과 MATCH 로 ─────────────────────────
# {T} = 표·그래프 접두어. 결과에는 이름만 싣는다(OCID 없음). 양쪽 정렬을 반드시 맞춘다 — 다른 행이 뜨면 비교가 아니다(개발노하우 3.3).

COMPARE_QUERIES = [
    {
        "label": "프로젝트 경계를 넘는 관계 (1단계)",
        "why": "서로 다른 프로젝트 리소스를 잇는 1단계 관계",
        "sql": """SELECT a.display_name AS src, a.project_key AS src_project, r.rel_type,
       b.display_name AS dst, b.project_key AS dst_project
FROM {T}env_relation r
JOIN {T}env_resource a ON a.ocid = r.src_ocid
JOIN {T}env_resource b ON b.ocid = r.dst_ocid
WHERE r.rel_type <> 'IN_COMPARTMENT'
  AND a.project_key <> b.project_key
  AND a.managed_by <> 'system' AND b.managed_by <> 'system'
ORDER BY src, rel_type, dst
FETCH FIRST 200 ROWS ONLY""",
        "pgq": """SELECT src, src_project, rel_type, dst, dst_project
FROM GRAPH_TABLE ({T}env_graph
    MATCH (a IS oci_resource) -[e IS relates]-> (b IS oci_resource)
    WHERE e.rel_type <> 'IN_COMPARTMENT'
      AND a.project_key <> b.project_key
      AND a.managed_by <> 'system' AND b.managed_by <> 'system'
    COLUMNS (a.display_name AS src, a.project_key AS src_project, e.rel_type AS rel_type,
             b.display_name AS dst, b.project_key AS dst_project)
)
ORDER BY src, rel_type, dst
FETCH FIRST 200 ROWS ONLY""",
    },
    {
        "label": "DB 에 두 단계로 기대는 리소스 (2단계)",
        "why": "2단계 경로: x → 중간 → DB",
        "sql": """SELECT x.display_name AS resource_name, r1.rel_type AS rel1, m.display_name AS via,
       r2.rel_type AS rel2, d.display_name AS db
FROM {T}env_relation r1
JOIN {T}env_relation r2 ON r2.src_ocid = r1.dst_ocid
JOIN {T}env_resource x ON x.ocid = r1.src_ocid
JOIN {T}env_resource m ON m.ocid = r1.dst_ocid
JOIN {T}env_resource d ON d.ocid = r2.dst_ocid
WHERE d.resource_type = 'AutonomousDatabase' AND x.ocid <> d.ocid
  AND r1.rel_type <> 'IN_COMPARTMENT' AND r2.rel_type <> 'IN_COMPARTMENT'
ORDER BY resource_name, rel1, via, rel2, db
FETCH FIRST 200 ROWS ONLY""",
        "pgq": """SELECT resource_name, rel1, via, rel2, db
FROM GRAPH_TABLE ({T}env_graph
    MATCH (x IS oci_resource) -[e1 IS relates]-> (m IS oci_resource) -[e2 IS relates]-> (d IS oci_resource)
    WHERE d.resource_type = 'AutonomousDatabase' AND x.ocid <> d.ocid
      AND e1.rel_type <> 'IN_COMPARTMENT' AND e2.rel_type <> 'IN_COMPARTMENT'
    COLUMNS (x.display_name AS resource_name, e1.rel_type AS rel1, m.display_name AS via,
             e2.rel_type AS rel2, d.display_name AS db)
)
ORDER BY resource_name, rel1, via, rel2, db
FETCH FIRST 200 ROWS ONLY""",
    },
    {
        "label": "쓰는데 접속 허용이 없는 연결 (패턴의 차집합)",
        "why": "DB 를 쓰는(USES) 리소스 중 접속 허용(ACL_ALLOWS)이 리소스 · 서브넷 · VCN 어디에도 없는 것",
        "sql": """SELECT v.display_name AS app, v.project_key AS app_project, d.display_name AS db
FROM {T}env_relation u
JOIN {T}env_resource v ON v.ocid = u.src_ocid
JOIN {T}env_resource d ON d.ocid = u.dst_ocid
WHERE u.rel_type = 'USES' AND d.resource_type = 'AutonomousDatabase'
  AND NOT EXISTS (SELECT 1 FROM {T}env_relation a
                  WHERE a.rel_type = 'ACL_ALLOWS' AND a.src_ocid = d.ocid AND a.dst_ocid = v.ocid)
  AND NOT EXISTS (SELECT 1 FROM {T}env_relation a
                  JOIN {T}env_relation i ON i.dst_ocid = a.dst_ocid AND i.rel_type = 'IN_SUBNET'
                  WHERE a.rel_type = 'ACL_ALLOWS' AND a.src_ocid = d.ocid AND i.src_ocid = v.ocid)
  AND NOT EXISTS (SELECT 1 FROM {T}env_relation a
                  JOIN {T}env_relation n ON n.dst_ocid = a.dst_ocid AND n.rel_type = 'IN_VCN'
                  JOIN {T}env_relation i ON i.dst_ocid = n.src_ocid AND i.rel_type = 'IN_SUBNET'
                  WHERE a.rel_type = 'ACL_ALLOWS' AND a.src_ocid = d.ocid AND i.src_ocid = v.ocid)
ORDER BY app, db
FETCH FIRST 200 ROWS ONLY""",
        "pgq": """SELECT app, app_project, db
FROM GRAPH_TABLE ({T}env_graph
    MATCH (v IS oci_resource) -[u IS relates]-> (d IS oci_resource)
    WHERE u.rel_type = 'USES' AND d.resource_type = 'AutonomousDatabase'
    COLUMNS (v.ocid AS v_ocid, d.ocid AS d_ocid, v.display_name AS app, v.project_key AS app_project, d.display_name AS db)
)
WHERE (v_ocid, d_ocid) NOT IN (
    SELECT v_ocid, d_ocid FROM GRAPH_TABLE ({T}env_graph            -- 리소스를 직접 허용
        MATCH (d IS oci_resource) -[a IS relates]-> (v IS oci_resource)
        WHERE a.rel_type = 'ACL_ALLOWS'
        COLUMNS (v.ocid AS v_ocid, d.ocid AS d_ocid))
    UNION ALL
    SELECT v_ocid, d_ocid FROM GRAPH_TABLE ({T}env_graph            -- 서브넷 단위로 허용
        MATCH (d IS oci_resource) -[a IS relates]-> (s IS oci_resource) <-[i IS relates]- (v IS oci_resource)
        WHERE a.rel_type = 'ACL_ALLOWS' AND i.rel_type = 'IN_SUBNET'
        COLUMNS (v.ocid AS v_ocid, d.ocid AS d_ocid))
    UNION ALL
    SELECT v_ocid, d_ocid FROM GRAPH_TABLE ({T}env_graph            -- VCN 단위로 허용
        MATCH (d IS oci_resource) -[a IS relates]-> (n IS oci_resource) <-[c IS relates]- (s IS oci_resource) <-[i IS relates]- (v IS oci_resource)
        WHERE a.rel_type = 'ACL_ALLOWS' AND c.rel_type = 'IN_VCN' AND i.rel_type = 'IN_SUBNET'
        COLUMNS (v.ocid AS v_ocid, d.ocid AS d_ocid))
)
ORDER BY app, db
FETCH FIRST 200 ROWS ONLY""",
    },
]


def compare_queries() -> list[dict]:
    """sql · pgq = 「직접 입력」 으로 가져갈 문장 — 스키마 접두어 없이(직접 입력은 서버가 출처의 스키마를 세션에 건다)."""
    return [{"index": i, "label": q["label"], "why": q["why"], "sql": q["sql"].replace("{T}", ""), "pgq": q["pgq"].replace("{T}", "")}
            for i, q in enumerate(COMPARE_QUERIES)]


async def compare(pool, source: str, index: int, mask: bool) -> dict:
    """같은 질문을 JOIN 과 SQL/PGQ 로 각각 실행한다. 응답 모양은 옛 /api/graph/compare 와 같다(sql_* / pgq_*) + 양쪽 실행계획(*_plan)."""
    t = prefix(source)
    if not 0 <= index < len(COMPARE_QUERIES):
        raise EnvError(f"없는 비교 질문입니다: {index}")
    q = COMPARE_QUERIES[index]
    out: dict = {"label": q["label"], "why": q["why"], "source": source}
    for side in ("sql", "pgq"):
        text = q[side].replace("{T}", t)
        out[f"{side}_query"] = text
        try:
            cols, rows, elapsed = await _fetch(pool, text)
            out[f"{side}_columns"] = cols
            out[f"{side}_data"] = [mask_any(r) for r in rows] if mask else rows
            out[f"{side}_elapsed"] = elapsed
        except Exception as e:
            logger.warning("env compare[%s] %s 실패: %s", index, side, redact(str(e)).splitlines()[0])
            out[f"{side}_error"] = str(e)
            continue
        try:
            out[f"{side}_plan"] = await _explain(pool, text)
        except Exception as e:
            logger.warning("env compare[%s] %s 실행계획 실패: %s", index, side, redact(str(e)).splitlines()[0])
            out[f"{side}_plan_error"] = redact(str(e)).splitlines()[0]
    return out


async def _explain(pool, sql: str) -> str:
    async with pool.acquire() as conn:
        return await explain_on(conn, sql)


async def explain_on(conn, sql: str) -> str:
    """EXPLAIN PLAN + DBMS_XPLAN.DISPLAY — `select_ai.get_explain_plan` 과 같은 방식. 동시 요청이 섞이지 않게 문장 id 를 따로 만든다.
    sql 은 저장소의 비교 질의이거나 `envask.check_custom` 을 통과한 문장만 받는다."""
    sid = f"ENV_{uuid.uuid4().hex[:20]}"
    async with conn.cursor() as cur:
        try:
            await cur.execute(f"EXPLAIN PLAN SET STATEMENT_ID = '{sid}' FOR {sql}")
            await cur.execute("SELECT plan_table_output FROM TABLE(DBMS_XPLAN.DISPLAY('PLAN_TABLE', :sid, 'TYPICAL'))", {"sid": sid})
            return "\n".join(r[0] for r in await cur.fetchall() if r[0] is not None)
        finally:
            await cur.execute("DELETE FROM plan_table WHERE statement_id = :sid", {"sid": sid})
            await conn.commit()


def graph_ddl_text() -> str:
    """샘플 그래프 DDL — 정의 파일이 정본이다(주석 줄은 뺀다)."""
    text = GRAPH_SQL_FILE.read_text(encoding="utf-8")
    return "\n".join(ln for ln in text.splitlines() if not ln.strip().startswith("--")).strip().rstrip(";")


async def graph_definition(pool, source: str) -> dict:
    """그래프가 있는지와 정의. 실제 환경의 정의는 데이터 쪽 소유라 읽기만 한다(같은 모양, 스키마만 다르다)."""
    t = prefix(source)
    exists, error = True, None
    try:
        await _fetch(pool, f"SELECT COUNT(*) AS n FROM GRAPH_TABLE ({t}env_graph MATCH (p IS project) COLUMNS (p.project_key AS k))")
    except Exception as e:
        exists, error = False, redact(str(e)).splitlines()[0]
        if "ORA-42421" not in error and "ORA-00942" not in error:
            logger.warning("env graph 확인 실패(%s): %s", source, error)
    return {"source": source, "exists": exists, "reason": error, "writable": source == "sample", "ddl": graph_ddl_text(),
            "note": None if source == "sample" else "실제 환경의 그래프는 데이터 쪽 스키마 소유입니다 — 같은 정의이고, 이 앱은 읽기만 합니다."}


async def sample_graph(pool, action: str) -> dict:
    """샘플 그래프 생성/삭제 — 정의만 만들고 지운다(표와 데이터는 그대로). 실제 환경에는 쓰지 않는다."""
    sql = graph_ddl_text() if action == "create" else "DROP PROPERTY GRAPH env_graph"
    try:
        async with pool.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.execute(sql)
        return {"message": "Property Graph 'ENV_GRAPH' 생성 완료" if action == "create" else "Property Graph 'ENV_GRAPH' 삭제 완료 — 표와 데이터는 그대로입니다",
                "sql_executed": sql}
    except Exception as e:
        err = str(e)
        if action == "drop" and ("ORA-42421" in err or "does not exist" in err.lower()):
            return {"message": "Property Graph 'ENV_GRAPH' 가 없습니다.", "sql_executed": sql}
        logger.warning("샘플 그래프 %s 실패: %s", action, redact(err).splitlines()[0])
        return {"error": err, "sql_executed": sql}


async def recent_sql(pool, scope: str = "graph") -> dict:
    """V$SQL 최근 쿼리 — graph: ENV_GRAPH 를 읽은 것(Property Graph) · all: ENV_ 표·그래프 아무거나(생산성 › OCI 환경 모니터링)."""
    like = "%ENV\\_%" if scope == "all" else "%ENV\\_GRAPH%"
    sql = f"""SELECT sql_id, SUBSTR(sql_text, 1, 200) AS sql_text,
       executions, elapsed_time/1000 AS elapsed_ms,
       TO_CHAR(last_active_time, 'HH24:MI:SS') AS last_active
FROM v$sql
WHERE UPPER(sql_text) LIKE '{like}' ESCAPE '\\'
  AND sql_text NOT LIKE '%v$sql%'
ORDER BY last_active_time DESC NULLS LAST
FETCH FIRST 10 ROWS ONLY"""
    try:
        cols, rows, _ = await _fetch(pool, sql)
        return {"columns": cols, "data": rows, "row_count": len(rows), "sql_executed": sql}
    except Exception as e:
        logger.warning("env recent-queries 실패: %s", redact(str(e)).splitlines()[0])
        return {"error": str(e), "sql_executed": sql}
