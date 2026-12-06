"""⑥ DB성능관리 — **합성** EXAchk 결과 zip (2026-12-04).

지어낸 Exadata(DB 서버 demodb01 · 02, 스토리지 서버 democel01~03, 클러스터 democlu, DB `DEMODB`)에서 2026-11-11 아침에 돈 것으로 꾸민 결과 한 벌.
자료 올리기가 꺼진 서버 · 테스트 · 캡처용. 실제 결과 zip 의 **모양**만 흉내 낸다: 폴더 하나 아래 upload/ 의 JSON 다섯 개(결과 · 요약 · 권고 · 메타 · 끝나지 않은 점검),
그 옆의 HTML 리포트 · log · outfiles(읽는 쪽이 열지 않는 것), (점검, 대상)마다 한 건인 결과, `\\n` 글자로 줄을 바꾼 상세 출력, HTML 로 된 권고.
**점검 항목 · 메시지 · 권고 글은 전부 여기서 지어 쓴 것**이고(EXAchk 의 글을 옮기지 않았다) 숫자도 지어낸 것이다. 읽는 쪽은 app/perf_exachk.py.

이야기: AWR · sar 표본과 같은 시스템. 1번 노드의 HugePages 가 모자라고(sar 표본의 낮 피크에 메모리 실사용이 오르는 노드), 셀 democel03 에
11-09 새벽의 경보가 남아 있다(sar 표본에서 그 셀의 값이 0 으로 찍힌 때). democel02 만 Flash 캐시가 WriteThrough 다.
"""
from __future__ import annotations

import hashlib
import io
import json
import zipfile

RUN = "exachk_demodb01_DEMODB_111126_093012"
STAMP = "2026-11-11 09:30:12"
END = "2026-11-11 09:48:53"
SCORE = 93
DBS = (("demodb01", "DEMODB1"), ("demodb02", "DEMODB2"))
ASMS = (("demodb01", "+ASM1"), ("demodb02", "+ASM2"))
DB_SERVERS = ("demodb01", "demodb02")
CELLS = ("democel01", "democel02", "democel03")
CLUSTER = "democlu"
SYSTEM = {"modelVersion": "22.1.0", "EngineeredSystems": "Exadata", "HardwareType": "X9M-2", "ExadataVersion": "23.1.10.0.0"}

_PLACES = {
    "HOST": [(h, "") for h in DB_SERVERS], "HOST_CELL": [(c, "") for c in CELLS], "HOST_ALL": [(h, "") for h in DB_SERVERS + CELLS],
    "STORAGE_CELL": [(c, "") for c in CELLS], "RDBMS": list(DBS), "RDBMS_1": [DBS[0]], "ASM": list(ASMS), "ASM_1": [ASMS[0]],
    "CRS": [(h, "") for h in DB_SERVERS], "CLUSTER": [(CLUSTER, "")], "RDBMS_HOME": [(h, "") for h in DB_SERVERS],
}


def _rec(benefit: str, risk: str, action: str) -> str:
    """권고 — EXAchk 가 내는 모양(<pre> · <br> · &lt;)으로."""
    def h(s: str) -> str:
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br>")
    return f"<pre>Benefit / Impact:<br><br>{h(benefit)}<br><br>Risk:<br><br>{h(risk)}<br><br>Action / Repair:<br><br>{h(action)}</pre>"


# (이름, 대상 자리, {자리 이름: 결과} — 없으면 기본, 기본 결과, 메시지, 기대값, 실제값, 상세 출력(자리마다 {node}), 권고 또는 None, 종류)
CHECKS: list[tuple] = [
    ("Control file has only one copy", "RDBMS", {}, "CRITICAL",
     "The database keeps a single control file. Losing that file stops the database.", "2 or more copies", "1",
     "control_files = +DATAC1/DEMODB/CONTROLFILE/current.261.1100000001\nv$controlfile rows = 1",
     _rec("A second copy in another disk group lets the database survive the loss of one control file without a restore.",
          "If the only control file is lost or corrupted, the database must be restored from backup.",
          "Add a second copy in the recovery disk group, then restart the instances in a rolling way:\n"
          "SQL> ALTER SYSTEM SET control_files='<current file>','+RECOC1' SCOPE=SPFILE SID='*';\n"
          "RMAN> RESTORE CONTROLFILE TO '+RECOC1' FROM '<current file>';"), "Best Practice"),
    ("HugePages do not cover the SGA of all instances", "HOST", {"demodb02": "PASS"}, "FAIL",
     "HugePages_Total is smaller than the combined SGA of the instances on this server.", ">= 71680 pages", "61440 pages",
     "Data from {node}:\nHugePages_Total:   61440\nHugePages_Free:      512\nHugepagesize:       2048 kB\nSGA of running instances: 140 GB",
     _rec("With enough HugePages the SGA uses large pages, which saves page table memory and avoids paging of shared memory.",
          "Part of the SGA falls back to small pages. Page tables grow with the number of sessions and memory pressure rises at peak load.",
          "Raise vm.nr_hugepages so that it covers every SGA on the server plus a small margin:\n"
          "# vi /etc/sysctl.conf   (vm.nr_hugepages = <pages>)\n# sysctl -p\nThen restart the instances one by one."), "Best Practice"),
    ("Online redo log files are small for the redo rate", "RDBMS", {}, "FAIL",
     "Log switches happen more often than every 15 minutes at peak.", ">= 15 minutes between switches", "about 4 minutes at peak",
     "Redo log groups per thread: 4\nSize of each member: 1 GB\nLog switches in the busiest hour (thread {node}): 14",
     _rec("Larger redo logs reduce checkpoints and log switch waits at peak.",
          "Frequent switches add checkpoint work and can make sessions wait on log file switch.",
          "Add larger groups, then drop the old ones after they become inactive:\n"
          "SQL> ALTER DATABASE ADD LOGFILE THREAD <n> GROUP <g> ('+DATAC1') SIZE 4G;"), "Best Practice"),
    ("Storage server has open critical alerts", "STORAGE_CELL", {"democel01": "PASS", "democel02": "PASS"}, "FAIL",
     "There are critical alerts that have not been examined.", "0 open critical alerts", "1",
     "CellCLI> LIST ALERTHISTORY WHERE severity='critical' AND examinedBy=''\n"
     "  3_1   2026-11-09T03:10:44+09:00   critical   \"Management server lost contact with the cell for 12 minutes\"",
     _rec("Reviewing alerts keeps real hardware or software faults from being missed.",
          "An unexamined critical alert may hide a fault that returns.",
          "Review the alert, fix the cause, then mark it examined:\n"
          "CellCLI> ALTER ALERTHISTORY <alert> examinedBy='<name>'"), "Best Practice"),
    ("Disk group free space cannot restore redundancy after a disk failure", "ASM_1", {}, "WARNING",
     "Free space in DATAC1 is below the space needed to re-mirror the largest failure group.", ">= 15% free", "11% free",
     "Disk group  Type    Total_GB  Free_GB  Required_mirror_free_GB\nDATAC1      HIGH    102400    11264    15360\nRECOC1      NORMAL   25600     9820     5120",
     _rec("Keeping that space free lets ASM restore full redundancy on its own after a disk or cell failure.",
          "After a failure the disk group stays at reduced redundancy until space is added.",
          "Free space in DATAC1 (purge or move data) or add grid disks."), "Best Practice"),
    ("Time synchronization uses a single server", "HOST_ALL", {"democel01": "PASS", "democel02": "PASS", "democel03": "PASS"}, "WARNING",
     "Only one NTP server is configured.", "2 or more servers", "1",
     "chronyc sources on {node}:\n^* 10.0.0.1    2   6   377    35   +120us[ +150us] +/-  12ms",
     _rec("Two or more time sources keep the clocks in step when one source is lost.",
          "If the only source fails, the clocks of the servers drift apart.",
          "Add a second server line to /etc/chrony.conf and restart chronyd."), "Best Practice"),
    ("Initialization parameters differ between instances", "RDBMS_1", {}, "WARNING",
     "Some parameters have different values on the two instances.", "Same value on all instances", "2 parameters differ",
     "Parameter              DEMODB1   DEMODB2\nparallel_max_servers   128       64\nopen_cursors           1000      300",
     _rec("Same settings give the same behavior wherever a session lands.",
          "Work behaves differently depending on the instance that serves it.",
          "Set the parameters for all instances:\nSQL> ALTER SYSTEM SET open_cursors=1000 SCOPE=BOTH SID='*';"), "Best Practice"),
    ("Fast recovery area usage is high", "RDBMS_1", {}, "WARNING",
     "The fast recovery area is more than 80% full.", "< 80%", "86%",
     "Name     Space_limit_GB  Used_GB  Reclaimable_GB\n+RECOC1  8192            7045     310",
     _rec("Room in the recovery area keeps archiving and flashback running.",
          "When the area fills, archiving stops and the database waits.",
          "Check the backup and deletion policy, then delete obsolete backups:\nRMAN> DELETE OBSOLETE;"), "Best Practice"),
    ("Flash cache mode differs between storage servers", "CLUSTER", {}, "WARNING",
     "One storage server runs its flash cache in WriteThrough mode, the others in WriteBack.", "Same mode on all cells", "WriteThrough on democel02",
     "democel01: WriteBack\ndemocel02: WriteThrough\ndemocel03: WriteBack",
     _rec("The same mode on every cell gives the same write latency everywhere.",
          "Writes to democel02 go to disk, so its write latency is higher at peak.",
          "Change democel02 to WriteBack following the documented procedure for the storage software version."), "Best Practice"),
    ("AWR retention is shorter than 8 days", "RDBMS_1", {}, "INFO",
     "AWR keeps snapshots for 7 days.", ">= 8 days", "7 days",
     "SNAP_INTERVAL  +00000 01:00:00.0\nRETENTION      +00007 00:00:00.0",
     _rec("Keeping more than a week lets a weekly cycle be compared with the same day of the week before.", "",
          "SQL> EXEC DBMS_WORKLOAD_REPOSITORY.MODIFY_SNAPSHOT_SETTINGS(retention => 11520);"), "Best Practice"),
    ("vm.min_free_kbytes is below the recommended value", "HOST", {}, "INFO",
     "The kernel keeps less free memory than recommended for this memory size.", ">= 1048576", "524288",
     "Data from {node}:\nvm.min_free_kbytes = 524288\nMemTotal: 1536 GB", None, "Best Practice"),
    ("Oracle home is missing a recommended one-off patch", "RDBMS_HOME", {}, "INFO",
     "One patch from the recommended list is not installed in the database home.", "Installed", "Not installed",
     "opatch lsinventory on {node}: patch 99000001 not found", None, "Patch"),
    ("Automatic SQL tuning task is disabled", "RDBMS_1", {}, "INFO",
     "The automatic SQL tuning task does not run in the maintenance window.", "ENABLED", "DISABLED",
     "client_name                status\nsql tuning advisor         DISABLED", None, "Best Practice"),
    ("SGA fits within physical memory", "RDBMS", {}, "PASS", "SGA_TARGET fits within physical memory.", "", "", "", None, "Best Practice"),
    ("All grid disks are online", "STORAGE_CELL", {}, "PASS", "All grid disks are ONLINE.", "", "", "", None, "Best Practice"),
    ("Smart flash log is enabled", "STORAGE_CELL", {}, "PASS", "Smart flash log is enabled.", "", "", "", None, "Best Practice"),
    ("Storage server memory is configured as expected", "STORAGE_CELL", {}, "PASS", "Memory configuration is correct.", "", "", "", None, "Best Practice"),
    ("Interconnect uses the private network", "CRS", {}, "PASS", "The cluster interconnect is on the private network.", "", "", "", None, "Best Practice"),
    ("Clusterware resources are online", "CRS", {}, "PASS", "All clusterware resources are online.", "", "", "", None, "Best Practice"),
    ("Listener runs on every database server", "CRS", {}, "PASS", "The listener is running.", "", "", "", None, "Best Practice"),
    ("Disk group compatibility attributes are set", "ASM", {}, "PASS", "compatible.asm and compatible.rdbms are set.", "", "", "", None, "Best Practice"),
    ("Archive log mode is on", "RDBMS", {}, "PASS", "The database runs in ARCHIVELOG mode.", "", "", "", None, "Best Practice"),
    ("Block checksum is enabled", "RDBMS", {}, "PASS", "DB_BLOCK_CHECKSUM is TYPICAL.", "", "", "", None, "Best Practice"),
    ("Block change tracking is enabled", "RDBMS_1", {}, "PASS", "Block change tracking is enabled.", "", "", "", None, "Best Practice"),
    ("Storage software versions match", "CLUSTER", {}, "PASS", "All cells run the same storage software.", "", "", "", None, "Best Practice"),
    ("Database servers run the same kernel", "CLUSTER", {}, "PASS", "All database servers run the same kernel.", "", "", "", None, "Best Practice"),
    ("Root file system has free space", "HOST_ALL", {}, "PASS", "The root file system has enough free space.", "", "", "", None, "Best Practice"),
    ("Swap space is configured", "HOST", {}, "PASS", "Swap space is configured.", "", "", "", None, "Best Practice"),
    ("SSH equivalence works between database servers", "HOST", {}, "PASS", "SSH equivalence works.", "", "", "", None, "Best Practice"),
    ("Oracle inventory is consistent", "RDBMS_HOME", {}, "PASS", "The inventory is consistent across homes.", "", "", "", None, "Best Practice"),
]
EXCEPTIONS = [("Collection of object statistics status", "RDBMS", "demodb02", "The check did not finish within 300 seconds.")]


def _id(name: str) -> str:
    return hashlib.md5(name.encode()).hexdigest().upper()


def _target(place_key: str) -> str:
    return {"HOST_CELL": "HOST", "HOST_ALL": "HOST", "RDBMS_1": "RDBMS", "ASM_1": "ASM"}.get(place_key, place_key)


def _results() -> list[dict]:
    out = []
    for name, places, per, default, msg, exp, act, detail, _rec_html, kind in CHECKS:
        for node, inst in _PLACES[places]:
            st = per.get(node, default)
            out.append({**SYSTEM, "exachkID": _id(name), "exachkName": name, "exachkStatus": st, "exachkTargetType": _target(places),
                        "NodeName": node, "InstanceName": inst, "DBName": "DEMODB" if inst.startswith("DEMODB") else "",
                        "exachkmessage": msg if st != "PASS" else f"{name} — passed", "exachkExpectedValue": exp if st != "PASS" else "",
                        "exachkActualValue": act if st != "PASS" else "",
                        "exachkMsgDetail": detail.format(node=node).replace("\n", "\\n") if st != "PASS" else "",
                        "exachkExecTimestamp": STAMP, "exachkType": kind, "RackIdentifier": "DEMORACK01"})
    return out


def _summary(results: list[dict]) -> dict:
    n = {s: sum(1 for r in results if r["exachkStatus"] == s) for s in ("CRITICAL", "FAIL", "WARNING", "INFO", "PASS")}
    return {
        "System Health Score": {"Score": SCORE, "Critical checks": n["CRITICAL"], "Failed checks": n["FAIL"], "Warning checks": n["WARNING"],
                                "Info checks": n["INFO"], "Passed checks": n["PASS"], "Total checks": len(results)},
        "Cluster Summary": {
            "Cluster Name": CLUSTER, "OS/Kernel Version": "LINUX X86-64 OELRHEL 8 5.4.17-2136.320.7.1.el8uek.x86_64",
            "CRS Home - Version": "/u01/app/19.0.0.0/grid - 19.21.0.0.0",
            "DB Home - Version - Names": {"/u01/app/oracle/product/19.0.0.0/dbhome_1 - 19.21.0.0.0 -  DEMODB database :: [Name, RAC/SingleInstance, Type, Role]":
                                          ["DEMODB, RAC, Traditional, PRIMARY"]},
            "Exadata Version": SYSTEM["ExadataVersion"], "Number of nodes": str(len(DB_SERVERS) + len(CELLS)),
            # 「호스트 : 장비 모델」 — 실제 결과의 모양(칸 맞춤 빈칸까지). 뒤는 관리(ILOM) 이름이 아니다
            "Database Servers": {str(len(DB_SERVERS)): [f"{h}   : {SYSTEM['HardwareType']}" for h in DB_SERVERS]},
            "Storage Servers": {str(len(CELLS)): [f"{c}   :   {SYSTEM['HardwareType']}" for c in CELLS]},
            "EXAchk Version": SYSTEM["modelVersion"], "Collection": RUN, "Duration": "18 mins, 41 seconds", "Executed by": "root",
        },
        "Maximum Availability Architecture (MAA) Scorecard": {
            "DATABASE FAILURE PREVENTION": ["FAIL", "[Updated: 2026-11-11] A single control file copy leaves the database exposed to the loss of one file."],
            "CORRUPTION PREVENTION AND DETECTION": ["PASS", "Block checksums are enabled and corruption checks are in place."],
            "BACKUP AND RECOVERY": ["WARNING", "The fast recovery area is close to full."],
            "CLIENT FAILOVER": ["INFO", "Services are defined; check that clients use them for failover."],
            "OPERATIONAL PRACTICES": ["PASS", "Alerts and health checks run on a schedule."],
        },
        "Infrastructure Software and Configuration Summary": {
            "Database Server": {
                "Exadata Software Version - [Host, [Value]]": [[",".join(DB_SERVERS), [SYSTEM["ExadataVersion"]]]],
                "Kernel Version - [Host, [Value]]": [[",".join(DB_SERVERS), ["5.4.17-2136.320.7.1.el8uek.x86_64"]]],
                "Memory - [Host, [Value]]": [[",".join(DB_SERVERS), ["1536 GB"]]],
            },
            "Storage Server": {
                "Exadata Software Version - [Host, [Value]]": [[",".join(CELLS), [SYSTEM["ExadataVersion"]]]],
                "Flash Cache Mode - [Host, [Value]]": [["democel01,democel03", ["WriteBack"]], ["democel02", ["WriteThrough"]]],
                "Flash Cache Size - [Host, [Value]]": [[",".join(CELLS), ["25.6 TB"]]],
            },
        },
    }


def build_sample_exachk_files() -> list[tuple[str, bytes]]:
    """(zip 안의 경로, 내용) — upload/ 의 JSON 과 읽는 쪽이 열지 않는 부속(HTML 리포트 · log · outfiles)."""
    results = _results()
    recs = [{"exachkID": _id(c[0]), "Recommendation": c[8]} for c in CHECKS if c[8]]
    meta = [{"start_time": STAMP, "end_time": END, "health_score": SCORE, "collection": RUN}]
    exc = [{"exachkCheckID": _id(n), "exachkName": n, "exachkTargetType": t, "NodeName": node, "Message": m} for n, t, node, m in EXCEPTIONS]

    def j(x) -> bytes:
        return json.dumps(x, ensure_ascii=False, indent=1).encode()
    up = f"{RUN}/upload/"
    return [
        (f"{RUN}/{RUN}.html", b"<html><head><title>EXAchk report (synthetic sample)</title></head><body><p>synthetic</p></body></html>"),
        (f"{RUN}/log/exachk.log", b"synthetic sample log\n"),
        (f"{RUN}/outfiles/check_env.out", b"synthetic sample output\n"),
        (f"{up}{RUN}_exachk_results.json", j(results)),
        (f"{up}exachk_summary.json", j(_summary(results))),
        (f"{up}exachk_recommendations.json", j(recs)),
        (f"{up}exachk_metadata.json", j(meta)),
        (f"{up}{RUN}_exachk_exceptions.json", j(exc)),
    ]


def build_sample_exachk_zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in build_sample_exachk_files():
            zf.writestr(zipfile.ZipInfo(name, date_time=(2026, 11, 11, 9, 48, 52)), data, zipfile.ZIP_DEFLATED)      # 시각 고정 — 바이트까지 같게
    return buf.getvalue()
