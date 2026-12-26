#!/usr/bin/env bash
# ⑥ 참고-KMS 의 지식 라이브러리를 운영 VM 으로 복사한다 (2026-12-26).
#
# 고치는 곳은 Mac 하나다(앱의 「참고-KMS」 편집기). 운영 웹은 복사본을 읽기만 한다(KMS_SHARE=on).
# 라이브러리는 저장소에 없다 — 이 스크립트도 git 을 거치지 않고 SSH 로 바로 보낸다.
#
#   scripts/kms_sync.sh            # 복사하고 두 쪽이 같은지 확인한다
#   scripts/kms_sync.sh --check    # 복사하지 않고 같은지만 본다 (다르면 종료 코드 1, 접속하지 못하면 2)
#
# 접속할 곳은 라이브러리 옆의 `_운영서버.txt` 한 줄(user@host) 또는 환경변수 KMS_SYNC_HOST. SSH 키는 KMS_SYNC_KEY(기본 ~/.ssh/ksh_oci_rsa).
# 앱을 다시 띄우지 않아도 된다 — 파일이 바뀌면 앱이 다시 읽는다.
set -euo pipefail
cd "$(dirname "$0")/.."

SRC="${KMS_DIR:-$HOME/Dev/db_tuning/20_KMS}"
DEST="${KMS_SYNC_DEST:-/opt/db26ai/kms}"
KEY="${KMS_SYNC_KEY:-$HOME/.ssh/ksh_oci_rsa}"
HOST="${KMS_SYNC_HOST:-$(head -1 "$SRC/_운영서버.txt" 2>/dev/null || true)}"
[ -f "$SRC/library/library.json" ] || { echo "지식 라이브러리가 없습니다: $SRC/library" >&2; exit 1; }
[ -n "$HOST" ] || { echo "접속할 곳이 없습니다 — $SRC/_운영서버.txt 에 user@host 한 줄을 적거나 KMS_SYNC_HOST 를 주세요" >&2; exit 1; }

SSH=(ssh -i "$KEY" -o ConnectTimeout=10 -o BatchMode=yes "$HOST")
# 파일마다의 해시를 이름 차례로 이어 다시 해시 — 두 쪽이 같은 명령으로 잰다. 고치기 전의 글(_지난판)과 숨김 파일은 보내지도 재지도 않는다
SUM='LC_ALL=C; export LC_ALL; find . -name _지난판 -prune -o -name ".*" ! -name . -prune -o -type f -print0 | sort -z | xargs -0 openssl dgst -sha256 -r | openssl dgst -sha256 -r | cut -c1-16; find . -name _지난판 -prune -o -name ".*" ! -name . -prune -o -type f -print | wc -l | tr -d " "'
mine=$(cd "$SRC/library" && bash -c "$SUM")

same() {
  local there
  there=$("${SSH[@]}" "if cd '$DEST/library' 2>/dev/null; then $SUM; else echo 없음; fi") || { echo "운영에 접속하지 못했습니다 — 접속이 허용된 네트워크인지 보세요(트러블슈팅 §1)" >&2; exit 2; }
  echo "Mac  : $(echo $mine)"
  echo "운영 : $(echo $there)"
  [ "$mine" = "$there" ]
}

if [ "${1:-}" = "--check" ]; then
  if same; then echo "같습니다"; else echo "다릅니다 — scripts/kms_sync.sh 로 복사하세요"; exit 1; fi
  exit 0
fi

echo "== 어긋난 항목 검사"
./venv/bin/python -m app.perf_kms "$SRC" | tail -3
echo "== 복사 ($DEST/library)"
# 묶는 것은 파이썬으로 한다 — macOS 의 tar 는 한글 파일 이름을 다른 모양(NFD)으로 바꿔, 리눅스에서 「판정기준.json」 을 못 찾는다.
# 새 폴더에 다 푼 다음 이름을 바꾼다 — 받다가 끊겨도 지금 라이브러리는 그대로다
./venv/bin/python -c '
import sys, tarfile, unicodedata
from pathlib import Path
root = Path(sys.argv[1])
with tarfile.open(fileobj=sys.stdout.buffer, mode="w|gz", format=tarfile.PAX_FORMAT) as t:
    for p in sorted(root.rglob("*")):
        rel = unicodedata.normalize("NFC", str(p.relative_to(root)))
        if p.is_file() and not any(x == "_지난판" or x.startswith(".") for x in rel.split("/")):
            t.add(p, arcname=rel)
' "$SRC/library" |
  "${SSH[@]}" "set -e; umask 077; mkdir -p '$DEST'; cd '$DEST'; rm -rf library.new; mkdir library.new; tar -xzf - -C library.new; test -f library.new/library.json; rm -rf library.old; if [ -d library ]; then mv library library.old; fi; mv library.new library; rm -rf library.old"
echo "== 확인"
same && echo "같습니다"
