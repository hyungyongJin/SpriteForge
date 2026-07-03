"""SpriteForge MVP① 파이프라인 CLI.

사용 예:
    python -m core.pipeline "chibi knight with sword" --size 32
    python -m core.pipeline "slime monster" --size 64 --colors 16 --seed 42
"""
import argparse
import io
import sys
from pathlib import Path

from PIL import Image

from .comfy_client import ComfyClient
from .workflow import build_txt2img, SHEET_PROMPT_TEMPLATE
from . import postprocess as pp

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "outputs"


def run(subject: str, size: int, colors: int, rows: int, cols: int,
        seed: int | None, checkpoint: str | None, raw_prompt: bool,
        host: str) -> Path:
    client = ComfyClient(host)
    if not client.is_alive():
        sys.exit(f"ComfyUI not reachable at {host} — 서버를 먼저 실행하세요")

    prompt = subject if raw_prompt else SHEET_PROMPT_TEMPLATE.format(subject=subject)
    kwargs = {"seed": seed}
    if checkpoint:
        kwargs["checkpoint"] = checkpoint
    wf = build_txt2img(prompt, **kwargs)

    print(f"[1/4] queueing: {prompt[:80]}...")
    pid = client.queue(wf)
    entry = client.wait(pid)
    raw = client.fetch_images(entry)[0]

    OUTPUT_DIR.mkdir(exist_ok=True)
    stem = "_".join(subject.split()[:4]).replace("/", "-")
    raw_path = OUTPUT_DIR / f"{stem}_raw.png"
    raw_path.write_bytes(raw)
    print(f"[2/4] generated → {raw_path}")

    nobg = pp.remove_background(raw)
    print("[3/4] background removed")

    cells = pp.split_grid(nobg, rows, cols)
    sprites = [pp.cell_to_sprite(c, size, colors) for c in cells]
    sheet = pp.assemble_sheet(sprites, cols)

    out_path = OUTPUT_DIR / f"{stem}_{size}px.png"
    sheet.save(out_path)
    print(f"[4/4] sheet {sheet.width}x{sheet.height} ({rows}x{cols} cells, "
          f"{size}px, {colors} colors) → {out_path}")
    return out_path


def main():
    ap = argparse.ArgumentParser(description="prompt → sprite sheet PNG")
    ap.add_argument("subject", help="캐릭터 묘사 (시트 프롬프트 틀에 삽입됨)")
    ap.add_argument("--size", type=int, default=32, help="스프라이트 한 변 px (기본 32)")
    ap.add_argument("--colors", type=int, default=32, help="팔레트 색 수 (기본 32)")
    ap.add_argument("--rows", type=int, default=2)
    ap.add_argument("--cols", type=int, default=2)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--checkpoint", default=None)
    ap.add_argument("--raw-prompt", action="store_true",
                    help="시트 프롬프트 틀 없이 subject를 그대로 사용")
    ap.add_argument("--host", default="http://127.0.0.1:8188")
    a = ap.parse_args()
    run(a.subject, a.size, a.colors, a.rows, a.cols,
        a.seed, a.checkpoint, a.raw_prompt, a.host)


if __name__ == "__main__":
    main()
