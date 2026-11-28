#!/usr/bin/env python3
"""OCI 환경 화면의 「샘플 환경」 적재 — 표 6개 + 그래프 ENV_GRAPH 를 앱 스키마에 만든다 (2026-11-28).

    ./venv/bin/python scripts/seed_env_sample.py            # 01 표 → 데이터(이 파일) → 03 그래프
    ./venv/bin/python scripts/seed_env_sample.py teardown   # 09

표·그래프 정의는 sql/seed/env_sample/ (정본은 oci-ksh-infra 의 07a — 스키마 OCIENV 와 같은 모양).
데이터는 이 파일이 정본이다: 가상의 회사 환경(리소스 51 · 관계 약 130)이고 OCID 는 `ex.` 으로 시작하는 가짜,
IP 는 문서 예시용 대역(203.0.113.0/24 · 10.0.0.0/16)이다. 실제 테넌시의 이름은 하나도 없다.

심어 둔 이야기(2026-11-28 실제 사고와 같은 모양): `shop-vm-web-01` 은 `corp-adb-main` 을 쓰는데(USES),
ADB 의 접속 허용 목록(ACL_ALLOWS)에는 그 VM 도 그 서브넷도 없다 — 「쓰는데 허용이 없는 연결」 질의가 이것을 찾는다.
다시 돌려도 된다(데이터를 지우고 다시 넣는다 — rel_id·finding_id 는 그때마다 새로 매겨진다).
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DIR = ROOT / "sql" / "seed" / "env_sample"
sys.path.insert(0, str(ROOT))


def split_statements(text: str) -> list[str]:
    """주석 줄을 걷어내고 줄 끝 `;` 로 자른다 — 이 폴더의 SQL 은 PL/SQL 블록이 없다.
    (seed_retail_demo 의 분할기는 빈 줄 뒤 주석 바로 아래 문장을 통째로 버린다 — 2026-11-28 실측, 그래서 따로 둔다.)"""
    body = "\n".join(ln for ln in text.splitlines() if not ln.strip().startswith("--"))
    return [st for st in (part.strip().rstrip(";").strip() for part in (body + "\n").split(";\n")) if st]

KST = dt.timezone(dt.timedelta(hours=9))
TF, ORM, MAN, SYS = "terraform:corp-infra", "orm:lab-stack", "manual", "system"
NS = "corp"   # 태그 네임스페이스 (실제 환경은 다른 이름 — 화면은 네임스페이스 이름에 기대지 않는다)

PROJECTS = [
    ("platform", "기반 환경", "corp/infra", "컴파트먼트, 네트워크, Vault, ADB. Terraform 으로 관리"),
    ("shop-app", "쇼핑몰 앱", "corp/shop-app", "쇼핑몰 웹·배치. VM 과 ADB 를 쓴다"),
    ("ai-lab", "AI 실습", "corp/ai-lab", "에이전트 실습 환경. Resource Manager 스택 lab-stack"),
    ("migration-test", "이관 테스트", "corp/migration-test", "이관 시나리오 테스트 (mig-*)"),
    ("system", "자동 생성", None, "OCI 가 자동으로 만든 리소스 (DNS, VNIC, 부트 볼륨 등)"),
    ("unclassified", "미분류", None, "어느 프로젝트 것인지 정해지지 않은 리소스"),
]


def tags(purpose=None, autostop=None, expiry=None, owner="ops@example.com"):
    d = {k: v for k, v in (("Owner", owner), ("Purpose", purpose), ("AutoStop", autostop), ("ExpiryDate", expiry)) if v is not None}
    return {"defined": {NS: d} if d else {}, "freeform": {}}


def vm(shape, ocpus, mem, private_ip, public_ip=None):
    d = {"shape": shape, "ocpus": ocpus, "memory_gb": mem, "private_ip": private_ip}
    if public_ip:
        d["public_ip"] = public_ip
    return d


# (ocid, 종류, 이름, 컴파트먼트, 상태, 프로젝트, 관리 주체, 켜짐, 생성일, 태그, 상세)
R = []


def res(ocid, rtype, name, comp, state, project, managed, running=False, created="2026-10-08", tg=None, details=None):
    R.append((ocid, rtype, name, comp, state, project, managed, running, created, tg, details))


# 컴파트먼트 (계약 07-1: 컴파트먼트도 리소스다)
res("ex.comp.root", "Compartment", "corp_root_comp", "tenancy", "ACTIVE", "platform", TF, tg=tags("platform"))
for c in ("net", "db", "sec", "app", "sbx"):
    res(f"ex.comp.{c}", "Compartment", f"corp_{c}_comp", "corp_root_comp", "ACTIVE", "platform", TF, tg=tags("platform"))

# 기반 환경
P = dict(project="platform", managed=TF, tg=tags("platform"))
res("ex.vcn.main", "Vcn", "corp-vcn-main", "corp_net_comp", "AVAILABLE", details={"cidr": "10.0.0.0/16"}, **P)
res("ex.subnet.pub", "Subnet", "corp-sn-pub-web", "corp_net_comp", "AVAILABLE", details={"cidr": "10.0.1.0/24", "public": True}, **P)
res("ex.subnet.app", "Subnet", "corp-sn-prv-app", "corp_net_comp", "AVAILABLE", details={"cidr": "10.0.2.0/24", "public": False}, **P)
res("ex.subnet.db", "Subnet", "corp-sn-prv-db", "corp_net_comp", "AVAILABLE", details={"cidr": "10.0.3.0/24", "public": False}, **P)
res("ex.sl.pub", "SecurityList", "corp-sl-pub", "corp_net_comp", "AVAILABLE", details={"ingress_rules": [
    {"port": 443, "source": "0.0.0.0/0"}, {"port": 22, "source": "203.0.113.0/24"},
    {"port": 8080, "source": "0.0.0.0/0", "note": "ai-lab"}, {"port": 22, "source": "0.0.0.0/0", "note": "ai-lab"}]}, **P)
res("ex.sl.prv", "SecurityList", "corp-sl-prv", "corp_net_comp", "AVAILABLE", details={"ingress_rules": [{"port": 1522, "source": "10.0.0.0/16"}]}, **P)
res("ex.nsg.db", "NetworkSecurityGroup", "corp-nsg-db", "corp_net_comp", "AVAILABLE", **P)
res("ex.igw", "InternetGateway", "corp-igw", "corp_net_comp", "AVAILABLE", **P)
res("ex.nat", "NatGateway", "corp-nat", "corp_net_comp", "AVAILABLE", **P)
res("ex.sgw", "ServiceGateway", "corp-sgw", "corp_net_comp", "AVAILABLE", **P)
res("ex.rt.pub", "RouteTable", "corp-rt-pub", "corp_net_comp", "AVAILABLE", **P)
res("ex.rt.prv", "RouteTable", "corp-rt-prv", "corp_net_comp", "AVAILABLE", **P)
res("ex.adb.main", "AutonomousDatabase", "corp-adb-main", "corp_db_comp", "AVAILABLE", "platform", TF, True, tg=tags("platform", "false"),
    details={"workload": "OLTP", "ecpu": 2, "storage_gb": 20, "whitelisted_ips": ["203.0.113.20", "ex.subnet.app"], "auto_start_stop": False})
res("ex.vault.main", "Vault", "corp-vlt-main", "corp_sec_comp", "ACTIVE", **P)
res("ex.key.main", "Key", "corp-key-main", "corp_sec_comp", "ENABLED", **P)
res("ex.secret.adbadmin", "VaultSecret", "corp-adb-admin-password", "corp_sec_comp", "ACTIVE", **P)
res("ex.bucket.logs", "Bucket", "corp-bkt-logs", "corp_sec_comp", "ACTIVE", **P)
res("ex.loggroup", "LogGroup", "corp-lg-main", "corp_sec_comp", "ACTIVE", **P)

# 쇼핑몰 앱
S = dict(project="shop-app", created="2026-10-11")
res("ex.vm.shopweb", "Instance", "shop-vm-web-01", "corp_app_comp", "RUNNING", managed=TF, running=True, tg=tags("shop-app", "false", owner="shop-team@example.com"),
    details=vm("VM.Standard.E5.Flex", 2, 16, "10.0.1.10", "203.0.113.10"), **S)
res("ex.vm.shopbatch", "Instance", "shop-vm-batch-01", "corp_app_comp", "STOPPED", managed=TF, tg=tags("shop-app", "true", owner="shop-team@example.com"),
    details=vm("VM.Standard.E5.Flex", 1, 8, "10.0.2.11"), **S)
res("ex.pip.shop", "PublicIp", "shop-pip-web-01", "corp_app_comp", "ASSIGNED", managed=TF, tg=tags("shop-app"), details={"ip_address": "203.0.113.10", "lifetime": "RESERVED"}, **S)
res("ex.lb.shop", "LoadBalancer", "shop-lb-01", "corp_app_comp", "ACTIVE", managed=MAN, running=True, tg=tags("shop-app", owner="shop-team@example.com"),
    details={"shape": "flexible", "min_mbps": 10, "max_mbps": 100, "ip_address": "203.0.113.11"}, **S)
res("ex.bucket.shop", "Bucket", "shop-bkt-assets", "corp_app_comp", "ACTIVE", managed=TF, tg=tags("shop-app"), **S)
res("ex.secret.shopdb", "VaultSecret", "shop-db-password", "corp_sec_comp", "ACTIVE", managed=TF, tg=tags("shop-app"), **S)

# AI 실습 (Resource Manager 스택 + 수작업)
L = dict(project="ai-lab", created="2026-11-20")
res("ex.orm.lab", "OrmStack", "lab-stack", "corp_app_comp", "ACTIVE", managed=MAN, tg=tags("ai-lab", expiry="2026-12-31", owner="lab-admin@example.com"), **L)
res("ex.vm.lab", "Instance", "lab-agent-vm", "corp_app_comp", "RUNNING", managed=ORM, running=True, tg=tags("ai-lab", "false", "2026-12-31", "lab-admin@example.com"),
    details=vm("VM.Standard.E5.Flex", 4, 32, "10.0.1.20", "203.0.113.20"), **L)
res("ex.pip.lab", "PublicIp", "lab-pip-01", "corp_app_comp", "ASSIGNED", managed=ORM, tg=tags("ai-lab"), details={"ip_address": "203.0.113.20", "lifetime": "EPHEMERAL"}, **L)
res("ex.nsg.lab", "NetworkSecurityGroup", "lab-nsg-agent", "corp_net_comp", "AVAILABLE", managed=ORM, tg=tags("ai-lab"), **L)
res("ex.bucket.lab", "Bucket", "lab-bkt-docs", "corp_app_comp", "ACTIVE", managed=ORM, tg=tags("ai-lab"), **L)
res("ex.policy.lab", "Policy", "lab-policy", "corp_root_comp", "ACTIVE", managed=MAN, tg=tags(owner=None),
    details={"statements": ["allow dynamic-group lab-vm-dg to read secret-family in compartment corp_sec_comp",
                            "allow dynamic-group lab-adb-dg to use generative-ai-family in compartment corp_root_comp"]}, **L)
res("ex.dg.lab", "DynamicGroup", "lab-vm-dg", "tenancy", "ACTIVE", managed=MAN, tg=tags(owner=None), **L)
res("ex.secret.labadmin", "VaultSecret", "lab-admin-password", "corp_sec_comp", "ACTIVE", managed=MAN, tg=tags("ai-lab", owner="lab-admin@example.com"), **L)

# 이관 테스트 (수작업, 꺼 둠)
M = dict(project="migration-test", managed=MAN, created="2026-11-05", tg=tags("migration-test", "true", "2026-11-15", "mig-team@example.com"))
res("ex.vcn.mig", "Vcn", "mig-src-vcn", "corp_sbx_comp", "AVAILABLE", details={"cidr": "172.16.0.0/16"}, **M)
res("ex.subnet.mig", "Subnet", "mig-src-sn", "corp_sbx_comp", "AVAILABLE", details={"cidr": "172.16.1.0/24", "public": False}, **M)
res("ex.vm.migsrc", "Instance", "mig-src-vm", "corp_sbx_comp", "STOPPED", details=vm("VM.Standard.E4.Flex", 2, 16, "172.16.1.10"), **M)
res("ex.vm.migtool", "Instance", "mig-tool-vm", "corp_sbx_comp", "STOPPED", details=vm("VM.Standard.E4.Flex", 2, 16, "172.16.1.11"), **M)
res("ex.vol.mig", "Volume", "mig-data-vol", "corp_sbx_comp", "AVAILABLE", details={"size_gb": 200}, **M)
res("ex.drg.mig", "Drg", "mig-drg", "corp_sbx_comp", "AVAILABLE", **M)

# 자동 생성
Y = dict(project="system", managed=SYS)
res("ex.dns.main", "DnsResolver", "corp-vcn-main", "corp_net_comp", "ACTIVE", **Y)
res("ex.vnic.shopweb", "Vnic", "shop-vm-web-01", "corp_app_comp", "AVAILABLE", details={"private_ip": "10.0.1.10", "public_ip": "203.0.113.10"}, **Y)
res("ex.vnic.lab", "Vnic", "lab-agent-vm", "corp_app_comp", "AVAILABLE", details={"private_ip": "10.0.1.20", "public_ip": "203.0.113.20"}, **Y)
res("ex.bv.shopweb", "BootVolume", "shop-vm-web-01 (Boot Volume)", "corp_app_comp", "AVAILABLE", details={"size_gb": 50}, **Y)
res("ex.bv.lab", "BootVolume", "lab-agent-vm (Boot Volume)", "corp_app_comp", "AVAILABLE", details={"size_gb": 100}, **Y)

# 미분류 (태그 없음 — 점검에 걸린다)
res("ex.vm.unknown", "Instance", "test-vm-tmp", "corp_app_comp", "RUNNING", "unclassified", MAN, True, "2026-11-26", {"defined": {}, "freeform": {}},
    vm("VM.Standard.E5.Flex", 1, 8, "10.0.1.99", "203.0.113.99"))
res("ex.bucket.tmp", "Bucket", "tmp-export", "corp_app_comp", "ACTIVE", "unclassified", MAN, False, "2026-11-27", {"defined": {}, "freeform": {"note": "임시"}})

# (src, dst, rel_type, rel_source, note)
REL = []


def rel(src, dst, t, source="api", note=None):
    REL.append((src, dst, t, source, note))


for x in ("subnet.pub", "subnet.app", "subnet.db", "sl.pub", "sl.prv", "nsg.db", "nsg.lab", "igw", "nat", "sgw", "rt.pub", "rt.prv", "dns.main"):
    rel(f"ex.{x}", "ex.vcn.main", "IN_VCN")
rel("ex.subnet.mig", "ex.vcn.mig", "IN_VCN")
rel("ex.subnet.pub", "ex.sl.pub", "PROTECTED_BY")
rel("ex.subnet.app", "ex.sl.prv", "PROTECTED_BY")
rel("ex.subnet.db", "ex.sl.prv", "PROTECTED_BY")
rel("ex.adb.main", "ex.nsg.db", "PROTECTED_BY")
rel("ex.vm.lab", "ex.nsg.lab", "PROTECTED_BY")
for v, s in (("vm.shopweb", "pub"), ("lb.shop", "pub"), ("vm.shopbatch", "app"), ("vm.lab", "pub"), ("adb.main", "db"), ("vm.unknown", "pub")):
    rel(f"ex.{v}", f"ex.subnet.{s}", "IN_SUBNET")
rel("ex.vm.migsrc", "ex.subnet.mig", "IN_SUBNET")
rel("ex.vm.migtool", "ex.subnet.mig", "IN_SUBNET")
for a, b in (("pip.shop", "vm.shopweb"), ("pip.lab", "vm.lab"), ("bv.shopweb", "vm.shopweb"), ("bv.lab", "vm.lab"), ("vnic.shopweb", "vm.shopweb"),
             ("vnic.lab", "vm.lab"), ("vol.mig", "vm.migsrc"), ("drg.mig", "vcn.mig"), ("drg.mig", "vcn.main")):
    rel(f"ex.{a}", f"ex.{b}", "ATTACHED_TO")
rel("ex.adb.main", "ex.vm.lab", "ACL_ALLOWS", note="공인 IP 로 허용")
rel("ex.adb.main", "ex.subnet.app", "ACL_ALLOWS", note="서브넷 단위 허용")
for a, b, n in (("vm.shopweb", "adb.main", "쇼핑몰 웹이 주문 DB 로 쓴다"), ("vm.shopbatch", "adb.main", "야간 배치"), ("vm.lab", "adb.main", "실습용 스키마"),
                ("lb.shop", "vm.shopweb", "백엔드"), ("vm.shopweb", "bucket.shop", "정적 파일"), ("vm.shopweb", "secret.shopdb", "DB 암호"),
                ("vm.lab", "bucket.lab", "문서 적재"), ("vm.lab", "secret.labadmin", "관리자 암호"), ("vm.migtool", "vm.migsrc", "이관 원본"),
                ("adb.main", "key.main", "암호화 키"), ("loggroup", "bucket.logs", "로그 보관"), ("policy.lab", "dg.lab", "정책의 주체(동적 그룹)")):
    rel(f"ex.{a}", f"ex.{b}", "USES", "curated", n)
for x in ("vm.lab", "pip.lab", "bucket.lab", "nsg.lab"):
    rel(f"ex.{x}", "ex.orm.lab", "MANAGED_BY")
for x in ("secret.adbadmin", "secret.shopdb", "secret.labadmin", "key.main"):
    rel(f"ex.{x}", "ex.vault.main", "IN_VAULT")
for x in ("vault.main", "adb.main", "bucket.lab"):
    rel("ex.policy.lab", f"ex.{x}", "GRANTS_ACCESS")
COMP_OCID = {"corp_root_comp": "ex.comp.root", **{f"corp_{c}_comp": f"ex.comp.{c}" for c in ("net", "db", "sec", "app", "sbx")}}
for r in R:
    if r[3] in COMP_OCID:
        rel(r[0], COMP_OCID[r[3]], "IN_COMPARTMENT")

FINDINGS = [
    ("ex.adb.main", "DRIFT", "WARN", "접속 허용 목록이 코드와 다르다 — shop-vm-web-01 의 공인 IP 가 빠져 있다"),
    ("ex.adb.main", "CROSS_PROJECT", "INFO", "접속 허용 목록에 AI 실습 VM 공인 IP 포함. AI 실습을 정리하면 함께 삭제"),
    ("ex.adb.main", "RUNNING_COST", "INFO", "2 ECPU 상시 가동 (자동 시작/중지 해제)"),
    ("ex.sl.pub", "CROSS_PROJECT", "INFO", "AI 실습용 규칙 2개(8080·22) 포함. AI 실습을 정리하면 함께 삭제"),
    ("ex.policy.lab", "UNMANAGED", "WARN", "코드 밖 수작업 정책. 테넌시 수준 동적 그룹 lab-vm-dg 를 대상으로 한다"),
    ("ex.policy.lab", "NO_PURPOSE", "WARN", "Purpose 태그가 없다"),
    ("ex.lb.shop", "UNMANAGED", "WARN", "코드 밖 수작업 로드밸런서"),
    ("ex.lb.shop", "RUNNING_COST", "INFO", "가변 로드밸런서 상시 가동"),
    ("ex.vm.shopweb", "RUNNING_COST", "INFO", "E5.Flex 2 OCPU/16GB 상시 가동"),
    ("ex.vm.lab", "RUNNING_COST", "INFO", "E5.Flex 4 OCPU/32GB 상시 가동"),
    ("ex.vm.unknown", "UNMANAGED", "WARN", "어느 코드에도 없는 수작업 VM"),
    ("ex.vm.unknown", "NO_PURPOSE", "WARN", "Purpose 태그가 없다"),
    ("ex.vm.unknown", "RUNNING_COST", "INFO", "E5.Flex 1 OCPU/8GB 가동 중"),
    ("ex.bucket.tmp", "NO_PURPOSE", "WARN", "Purpose 태그가 없다"),
    ("ex.vm.migsrc", "EXPIRED", "WARN", "ExpiryDate(2026-11-15)가 지났다"),
    ("ex.vm.migtool", "EXPIRED", "WARN", "ExpiryDate(2026-11-15)가 지났다"),
]

RUNS = [
    (1, dt.datetime(2026, 11, 21, 9, 0, tzinfo=KST), "corp_root_comp", len(R) - 1, "샘플 환경 — 첫 수집"),
    (2, dt.datetime(2026, 11, 28, 9, 0, tzinfo=KST), "corp_root_comp", len(R), "샘플 환경 — 가상의 회사, OCID·IP 는 가짜"),
]
# (run_id, ocid, 이름, 종류, 변경, 바뀐 항목)
CHANGES = [
    (2, "ex.adb.main", "corp-adb-main", "AutonomousDatabase", "UPDATED",
     {"whitelisted_ips": {"before": ["203.0.113.10", "203.0.113.20", "ex.subnet.app"], "after": ["203.0.113.20", "ex.subnet.app"]}}),
    (2, "ex.sl.pub", "corp-sl-pub", "SecurityList", "UPDATED", {"ingress_rules": {"before": 2, "after": 4}}),
    (2, "ex.vm.shopbatch", "shop-vm-batch-01", "Instance", "UPDATED", {"lifecycle_state": {"before": "RUNNING", "after": "STOPPED"}}),
    (2, "ex.vm.unknown", "test-vm-tmp", "Instance", "CREATED", None),
    (2, "ex.bucket.tmp", "tmp-export", "Bucket", "CREATED", None),
    (2, "ex.vm.shopold", "shop-vm-old-01", "Instance", "DELETED", None),
]


async def load() -> None:
    from app.database import connect_standalone

    conn = await connect_standalone()
    try:
        cur = conn.cursor()
        for stmt in split_statements((DIR / "01_tables.sql").read_text(encoding="utf-8")):
            await cur.execute(stmt)
        print("── 01_tables.sql OK")
        for t in ("env_finding", "env_change", "env_relation", "env_resource", "env_project", "env_run"):
            await cur.execute(f"DELETE FROM {t}")
        await cur.executemany("INSERT INTO env_project (project_key, name, repo, description) VALUES (:1, :2, :3, :4)", PROJECTS)
        await cur.executemany("INSERT INTO env_run (run_id, collected_at, scope_root, resource_count, note) VALUES (:1, :2, :3, :4, :5)", RUNS)
        for (ocid, rtype, name, comp, state, project, managed, running, created, tg, details) in R:
            y, m, d = map(int, created.split("-"))
            await cur.execute(
                """INSERT INTO env_resource (ocid, resource_type, display_name, compartment, lifecycle_state, time_created,
                                             project_key, managed_by, is_running, tags, details, last_run_id)
                   VALUES (:ocid, :rtype, :name, :comp, :state, :created, :project, :managed, :running, JSON(:tags), JSON(:details), 2)""",
                dict(ocid=ocid, rtype=rtype, name=name, comp=comp, state=state, created=dt.datetime(y, m, d, 10, 0, tzinfo=KST), project=project,
                     managed=managed, running=bool(running), tags=json.dumps(tg if tg is not None else tags(project), ensure_ascii=False),
                     details=json.dumps(details or {}, ensure_ascii=False)))
        await cur.executemany("INSERT INTO env_relation (src_ocid, dst_ocid, rel_type, rel_source, note) VALUES (:1, :2, :3, :4, :5)", REL)
        await cur.executemany("INSERT INTO env_finding (ocid, rule_key, severity, message) VALUES (:1, :2, :3, :4)", FINDINGS)
        for (run_id, ocid, name, rtype, ctype, fields) in CHANGES:
            await cur.execute("INSERT INTO env_change (run_id, ocid, display_name, resource_type, change_type, changed_fields) VALUES (:1, :2, :3, :4, :5, JSON(:6))",
                              [run_id, ocid, name, rtype, ctype, json.dumps(fields, ensure_ascii=False) if fields is not None else "null"])
        await conn.commit()
        for stmt in split_statements((DIR / "03_graph.sql").read_text(encoding="utf-8")):
            await cur.execute(stmt)
        print("── 03_graph.sql OK")
        await cur.execute("""SELECT (SELECT COUNT(*) FROM env_project), (SELECT COUNT(*) FROM env_resource), (SELECT COUNT(*) FROM env_relation),
                                    (SELECT COUNT(*) FROM env_relation WHERE rel_type <> 'IN_COMPARTMENT'), (SELECT COUNT(*) FROM env_finding), (SELECT COUNT(*) FROM env_change) FROM dual""")
        print("프로젝트·리소스·관계·(컴파트먼트 제외)·점검·변경:", await cur.fetchone())
        await cur.execute("""SELECT COUNT(*) FROM GRAPH_TABLE (env_graph MATCH (a IS oci_resource) -[e IS relates]-> (b IS oci_resource)
                                                               WHERE e.rel_type <> 'IN_COMPARTMENT' COLUMNS (e.rel_type AS t))""")
        print("그래프 질의(관계 수):", (await cur.fetchone())[0])
    finally:
        await conn.close()


async def teardown() -> None:
    from app.database import connect_standalone

    conn = await connect_standalone()
    try:
        cur = conn.cursor()
        for stmt in split_statements((DIR / "09_teardown.sql").read_text(encoding="utf-8")):
            await cur.execute(stmt)
            print("   OK ", " ".join(stmt.split())[:70])
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(teardown() if sys.argv[1:] == ["teardown"] else load())
