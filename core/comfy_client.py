"""ComfyUI HTTP API 클라이언트 — websocket 없이 폴링으로 동작."""
import json
import time
import urllib.request
import urllib.error
import urllib.parse

DEFAULT_HOST = "http://127.0.0.1:8188"


class ComfyClient:
    def __init__(self, host: str = DEFAULT_HOST):
        self.host = host.rstrip("/")

    def _get(self, path: str) -> bytes:
        with urllib.request.urlopen(self.host + path, timeout=30) as r:
            return r.read()

    def is_alive(self) -> bool:
        try:
            self._get("/system_stats")
            return True
        except (urllib.error.URLError, OSError):
            return False

    def upload_image(self, png_bytes: bytes, name: str) -> str:
        """참조 이미지를 ComfyUI input 폴더로 업로드 → 저장된 파일명 반환."""
        boundary = "----spriteforge"
        body = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="image"; filename="{name}"\r\n'
            f"Content-Type: image/png\r\n\r\n"
        ).encode() + png_bytes + f"\r\n--{boundary}--\r\n".encode()
        req = urllib.request.Request(
            self.host + "/upload/image", data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())["name"]

    def queue(self, workflow: dict) -> str:
        """워크플로 큐잉 → prompt_id 반환."""
        data = json.dumps({"prompt": workflow}).encode()
        req = urllib.request.Request(
            self.host + "/prompt", data=data,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=30) as r:
            resp = json.loads(r.read())
        if "error" in resp:
            raise RuntimeError(f"queue failed: {resp['error']}")
        return resp["prompt_id"]

    def wait(self, prompt_id: str, timeout: float = 600, poll: float = 2.0) -> dict:
        """완료까지 폴링 → history 항목 반환."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            hist = json.loads(self._get(f"/history/{prompt_id}"))
            if prompt_id in hist:
                entry = hist[prompt_id]
                status = entry.get("status", {})
                if status.get("status_str") == "error":
                    raise RuntimeError(f"generation error: {json.dumps(status)[:500]}")
                if entry.get("outputs"):
                    return entry
                if status.get("completed"):
                    raise RuntimeError(
                        "completed but no outputs (전체 노드 캐시 히트?) — "
                        "workflow의 filename_prefix 캐시 무효화 확인")
            time.sleep(poll)
        raise TimeoutError(f"prompt {prompt_id} not finished in {timeout}s")

    def fetch_images(self, history_entry: dict) -> list[bytes]:
        """history 항목에서 생성 이미지들을 다운로드."""
        images = []
        for node_output in history_entry["outputs"].values():
            for img in node_output.get("images", []):
                q = urllib.parse.urlencode({
                    "filename": img["filename"],
                    "subfolder": img.get("subfolder", ""),
                    "type": img.get("type", "output"),
                })
                images.append(self._get(f"/view?{q}"))
        return images
