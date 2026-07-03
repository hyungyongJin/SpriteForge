"""ComfyUI 서버 수명주기 관리 — 생성할 때만 켜고 끝나면 내린다 (RAM/VRAM 확보)."""
import os
import signal
import subprocess
import time
from pathlib import Path

from .comfy_client import ComfyClient

COMFY_DIR = Path.home() / "ComfyUI"
COMFY_PYTHON = COMFY_DIR / "venv" / "bin" / "python"
LOG_PATH = Path("/tmp/spriteforge_comfyui.log")


def find_pid() -> int | None:
    r = subprocess.run(["pgrep", "-f", r"main\.py --listen"],
                       capture_output=True, text=True)
    for pid in r.stdout.split():
        # 같은 문자열을 품은 셸 래퍼는 제외하고 파이썬 프로세스만
        try:
            argv0 = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")[0]
        except OSError:
            continue
        if b"python" in argv0:
            return int(pid)
    return None


def ensure_up(host: str = "http://127.0.0.1:8188", timeout: float = 180) -> None:
    """서버가 없으면 기동하고 응답할 때까지 대기."""
    client = ComfyClient(host)
    if client.is_alive():
        return
    print(f"[server] starting ComfyUI ... (log: {LOG_PATH})")
    with open(LOG_PATH, "w") as log:
        subprocess.Popen(
            [str(COMFY_PYTHON), "main.py", "--listen", "127.0.0.1", "--port", "8188"],
            cwd=COMFY_DIR, stdout=log, stderr=subprocess.STDOUT,
            start_new_session=True,  # 파이프라인 프로세스 종료와 무관하게 유지
        )
    deadline = time.time() + timeout
    while time.time() < deadline:
        if client.is_alive():
            print("[server] up")
            return
        time.sleep(2)
    raise TimeoutError(f"ComfyUI not up in {timeout}s — {LOG_PATH} 확인")


def shutdown() -> None:
    """실행 중인 ComfyUI 프로세스 종료 (누가 띄웠든)."""
    pid = find_pid()
    if pid is None:
        return
    try:
        os.kill(pid, signal.SIGTERM)
        for _ in range(20):
            if find_pid() is None:
                print("[server] ComfyUI stopped")
                return
            time.sleep(0.5)
        os.kill(pid, signal.SIGKILL)
        print("[server] ComfyUI killed")
    except ProcessLookupError:
        print("[server] ComfyUI stopped")
