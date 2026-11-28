"""OCI 직렬 콘솔 드라이버 — SSH 키를 잃은 VM 에 키를 다시 넣을 때 GRUB 을 붙잡는다 (2026-11-28, ksh-vm-demo-01 복구에 씀).

이 OL9 이미지는 GRUB 메뉴를 숨긴다 — 펌웨어·GRUB 에 Esc 를 정확한 간격으로 보내야 메뉴가 나오고, 나오면 5초 카운트다운이다.
브라우저(Cloud Shell)로는 타이밍이 안 맞았다. 이 스크립트가 콘솔 연결 SSH 를 pty 로 띄워 출력은 로그 파일에 쌓고,
FIFO 로 받은 명령을 콘솔에 보낸다. `auto` 는 Esc 를 0.4초마다 보내다가 GRUB 메뉴를 보는 즉시 `e`(편집기)를 누른다.

절차 (docs/guides/02_운영_가이드.md 「SSH 키를 잃었을 때」)
  1. 콘솔: 인스턴스 → OS Management → Console connection → Create local connection(공개키 붙여넣기) → ⋮ → Copy serial console connection for Linux/Mac
  2. python scripts/serial_console_driver.py "<그 ssh 명령 + -i 키 · -o HostKeyAlgorithms=+ssh-rsa · -o PubkeyAcceptedAlgorithms=+ssh-rsa>" console.log console.fifo &
  3. echo auto > console.fifo  → 콘솔에서 강제 재부팅 → 로그에 "GRUB menu -> e" 가 찍히면 편집기다(시간 제한 없음)
  4. echo 'send \x0e' (Ctrl-N, 다음 줄) 로 linux 줄까지 → 'send \x05'(Ctrl-E, 줄 끝) → 'send  init=/bin/bash' → 'send \x18'(Ctrl-X, 부팅)
     — 화살표는 ESC 로 시작해 "편집 버리기" 로 읽힐 수 있어 쓰지 않는다
  5. bash-5.1# 에서: load_policy -i → mount -o remount,rw / → authorized_keys 에 추가 → sync → reboot -f
  6. 콘솔 연결은 지운다

명령(FIFO 에 한 줄씩):
  auto           Esc 를 0.4초마다 → 펌웨어 부팅 장치 메뉴면 Enter, GRUB 메뉴면 곧바로 e, grub> 로 넘어갔으면 normal
  spam on [키]   0.1초마다 키(기본 ESC)를 계속 보낸다. 메뉴 표시가 보이면 저절로 멈춘다
  spam off
  send <문자열>   unicode_escape 로 풀어 보낸다 — 예: send e · send \\x05 (Ctrl-E) · send \\x18 (Ctrl-X) · send ls\\r
  quit
사용: python serial_console_driver.py "<ssh 명령>" <로그 경로> <fifo 경로>
"""
import codecs
import os
import pty
import select
import sys
import time

cmd, log_path, fifo = sys.argv[1], sys.argv[2], sys.argv[3]
log = open(log_path, "ab", buffering=0)
if not os.path.exists(fifo):
    os.mkfifo(fifo)
pid, fd = pty.fork()
if pid == 0:
    os.execvp("/bin/sh", ["/bin/sh", "-c", cmd])

ffd = os.open(fifo, os.O_RDONLY | os.O_NONBLOCK)
spam, spam_key, last, buf, tail = False, b"\x1b", 0.0, b"", b""
auto = ""            # "" | "fw" | "grub"
interval = 0.1
MENU = [b"Boot Manager", b"GNU GRUB", b"Use the ", b"Press enter", b"Boot Maintenance", b"Device Manager",
        b"Select Language", b"grub>", b"Continue", b"Setup"]


def note(msg: str) -> None:
    log.write(f"\n[driver {time.strftime('%H:%M:%S')}] {msg}\n".encode())


note(f"started pid={pid}")
while True:
    r, _, _ = select.select([fd, ffd], [], [], 0.05)
    if fd in r:
        try:
            data = os.read(fd, 4096)
        except OSError:
            note("console closed")
            break
        if not data:
            note("console EOF")
            break
        log.write(data)
        tail = (tail + data)[-6000:]
        if auto in ("fw", "grub") and b"select boot device" in tail:
            os.write(fd, b"\r")                 # 펌웨어 부팅 장치 메뉴 — 기본(Oracle Linux)으로 Enter, 다시 GRUB 을 노린다
            note("boot device menu -> Enter (Oracle Linux), catching GRUB")
            auto, spam, interval, tail = "grub", True, 0.4, b""
        elif auto in ("fw", "grub") and b"to select which entry" in tail:
            spam = False
            os.write(fd, b"e")                  # GRUB 메뉴 — 카운트다운 전에 곧바로 편집기
            note("GRUB menu -> e (editor), manual from here")
            auto, tail = "", b""
        elif auto in ("fw", "grub") and b"grub>" in tail:
            spam = False
            os.write(fd, b"normal\r")           # ESC 가 넘쳐 명령줄로 갔다 — 메뉴로 돌아가면 위 분기가 e 를 누른다
            note("grub> prompt -> normal")
            auto, tail = "grub", b""
        elif auto == "" and spam and any(m in tail for m in MENU):
            spam = False
            note("menu text detected -> spam off")
    if ffd in r:
        chunk = os.read(ffd, 4096)
        if not chunk:                      # 쓰는 쪽이 닫혔다 — 다시 연다(안 그러면 EOF 로 바쁜 루프)
            os.close(ffd)
            ffd = os.open(fifo, os.O_RDONLY | os.O_NONBLOCK)
            continue
        buf += chunk
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            s = line.decode("utf-8", "replace")
            if s.startswith("spam on"):
                parts = s.split(" ", 2)
                spam_key = codecs.decode(parts[2], "unicode_escape").encode("latin-1") if len(parts) > 2 else b"\x1b"
                spam, tail = True, b""
                note(f"spam on {spam_key!r}")
            elif s == "auto":
                auto, spam, spam_key, interval, tail = "fw", True, b"\x1b", 0.4, b""
                note("auto: fw (ESC every 0.4s until boot device menu)")
            elif s == "spam off":
                spam = False
                note("spam off")
            elif s.startswith("send "):
                payload = codecs.decode(s[5:], "unicode_escape").encode("latin-1")
                os.write(fd, payload)
                note(f"sent {payload!r}")
            elif s == "quit":
                note("quit")
                os.kill(pid, 15)
                sys.exit(0)
    if spam and time.time() - last > interval:
        os.write(fd, spam_key)
        last = time.time()
