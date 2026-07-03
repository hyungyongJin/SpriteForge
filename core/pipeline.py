"""SpriteForge MVP① 파이프라인 CLI.

사용 예:
    python -m core.pipeline "chibi knight with sword" --size 32
    python -m core.pipeline "slime monster" --size 64 --colors 16 --seed 42
"""
import argparse
import json
import time
from pathlib import Path

from .comfy_client import ComfyClient
from .workflow import build_txt2img, SHEET_PROMPT_TEMPLATE, CHAR_PROMPT_TEMPLATE
from . import postprocess as pp

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "outputs"


def output_dir() -> Path:
    """오늘 날짜 폴더 (outputs/YYYY-MM-DD) — 없으면 생성."""
    d = OUTPUT_DIR / time.strftime("%Y-%m-%d")
    d.mkdir(parents=True, exist_ok=True)
    return d


def write_meta(out_path: Path, workflow: dict, **params) -> None:
    """재현용 메타데이터를 출력 PNG 옆 JSON으로 저장 (시드·프롬프트·파라미터)."""
    ks = workflow["5"]["inputs"]
    meta = {
        "prompt": workflow["2"]["inputs"]["text"],
        "negative": workflow["3"]["inputs"]["text"],
        "checkpoint": workflow["1"]["inputs"]["ckpt_name"],
        "seed": ks["seed"],
        "steps": ks["steps"],
        "cfg": ks["cfg"],
        "sampler": f'{ks["sampler_name"]}/{ks["scheduler"]}',
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        **params,
    }
    out_path.with_suffix(".json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=1))


def run(subject: str, size: int, colors: int, grid: str | None,
        seed: int | None, checkpoint: str | None, raw_prompt: bool,
        host: str, single: bool = False, ref: str | None = None,
        ref_weight: float = 0.4, pose: str | None = None,
        pose_strength: float = 0.7, keep_alive: bool = False,
        godot: bool = False, bg: str = "magenta") -> Path:
    from . import server
    server.ensure_up(host)
    client = ComfyClient(host)

    template = CHAR_PROMPT_TEMPLATE if single else SHEET_PROMPT_TEMPLATE
    if not raw_prompt:
        from .workflow import clean_subject
        subject = clean_subject(subject)
    prompt = subject if raw_prompt else template.format(subject=subject, bg=bg)
    kwargs = {"seed": seed}
    if not raw_prompt:
        from .workflow import negative_for_bg
        kwargs["negative"] = negative_for_bg(bg)
    if checkpoint:
        kwargs["checkpoint"] = checkpoint
    if ref:
        ref_bytes = pp.flatten_ref(Path(ref).read_bytes(), bg)
        kwargs["ref_image"] = client.upload_image(ref_bytes, Path(ref).name)
        kwargs["ref_weight"] = ref_weight
    if pose:
        pose_bytes = Path(pose).read_bytes()
        kwargs["pose_image"] = client.upload_image(pose_bytes, Path(pose).name)
        kwargs["pose_strength"] = pose_strength
    wf = build_txt2img(prompt, **kwargs)

    print(f"[1/4] queueing (seed {wf['5']['inputs']['seed']}): {prompt[:80]}...")
    try:
        pid = client.queue(wf)
        entry = client.wait(pid)
        raw = client.fetch_images(entry)[0]
    finally:
        # 생성만 끝나면 서버는 내린다 — 후처리는 CPU 작업 (--keep-alive로 유지)
        if not keep_alive:
            server.shutdown()

    out_dir = output_dir()
    stem = "".join(ch if ch.isalnum() or ch in "-_" else "_"
                   for ch in "_".join(subject.split()[:4]))
    raw_path = out_dir / f"{stem}_raw.png"
    raw_path.write_bytes(raw)
    print(f"[2/4] generated → {raw_path}")

    nobg = pp.remove_background_auto(raw)
    print("[3/4] background removed")

    if single:
        # 1단계: 참조용 캐릭터 원본 — 가장 큰 스프라이트 하나를 풀해상도로 저장
        cells = pp.detect_sprites(nobg)
        best = max(cells, key=lambda c: c.width * c.height)
        out_path = out_dir / f"{stem}_char.png"
        best.save(out_path)
        write_meta(out_path, wf, mode="single")
        print(f"[4/4] character {best.width}x{best.height} → {out_path}")
        return out_path

    if grid:  # 폴백: 균등 분할 (예: --grid 2x2)
        rows, cols = map(int, grid.lower().split("x"))
        cells = pp.split_grid(nobg, rows, cols)
    else:
        cells = pp.detect_sprites(nobg)
        cols = min(4, len(cells)) or 1
    sprites = pp.cells_to_sprites(cells, size)
    sheet = pp.quantize_rgba(pp.assemble_sheet(sprites, cols), colors)

    out_path = out_dir / f"{stem}_{size}px.png"
    sheet.save(out_path)
    write_meta(out_path, wf, mode="sheet", size=size, colors=colors,
               sprites=len(sprites), ref=ref, ref_weight=ref_weight if ref else None,
               pose=pose, pose_strength=pose_strength if pose else None)
    print(f"[4/4] sheet {sheet.width}x{sheet.height} ({len(sprites)} sprites, "
          f"{size}px, {colors} colors) → {out_path}")
    if godot:
        from .godot_export import export_tres
        export_tres(out_path, size)
    return out_path


def main():
    ap = argparse.ArgumentParser(description="prompt → sprite sheet PNG")
    ap.add_argument("subject", help="캐릭터 묘사 (시트 프롬프트 틀에 삽입됨)")
    ap.add_argument("--size", type=int, default=32, help="스프라이트 한 변 px (기본 32)")
    ap.add_argument("--colors", type=int, default=32, help="팔레트 색 수 (기본 32)")
    ap.add_argument("--grid", default=None,
                    help="자동 검출 대신 균등 분할 (예: 2x2)")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--checkpoint", default=None)
    ap.add_argument("--raw-prompt", action="store_true",
                    help="시트 프롬프트 틀 없이 subject를 그대로 사용")
    ap.add_argument("--host", default="http://127.0.0.1:8188")
    ap.add_argument("--single", action="store_true",
                    help="1단계: 정면 idle 단일 캐릭터 생성 (참조용 원본)")
    ap.add_argument("--ref", default=None,
                    help="2단계: 참조 이미지 경로 → IPAdapter로 정체성 주입")
    ap.add_argument("--ref-weight", type=float, default=0.4)
    ap.add_argument("--pose", default=None,
                    help="포즈 스케치 경로 → ProMax ControlNet(scribble)")
    ap.add_argument("--pose-strength", type=float, default=0.7)
    ap.add_argument("--keep-alive", action="store_true",
                    help="생성 후 ComfyUI 서버를 내리지 않음 (연속 작업용)")
    ap.add_argument("--godot", action="store_true",
                    help="시트 옆에 Godot SpriteFrames .tres도 생성")
    ap.add_argument("--bg", default="magenta", choices=["magenta", "green"],
                    help="크로마키 배경 키 색 — 캐릭터 옷 색과 겹치지 않는 쪽 선택")
    a = ap.parse_args()
    run(a.subject, a.size, a.colors, a.grid,
        a.seed, a.checkpoint, a.raw_prompt, a.host,
        a.single, a.ref, a.ref_weight, a.pose, a.pose_strength,
        a.keep_alive, a.godot, a.bg)


if __name__ == "__main__":
    main()
