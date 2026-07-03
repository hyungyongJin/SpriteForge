"""스프라이트 시트 PNG → Godot 4 SpriteFrames(.tres) 익스포트.

ProjectD tools/sprite_pipeline.py 이식 + 개선: 프레임별 PNG 분리 대신
시트 1장을 ext_resource로 두고 AtlasTexture region으로 참조 (파일 1+1개).

사용 예:
    python3 -m core.godot_export outputs/fox_32px.png
    python3 -m core.godot_export outputs/fox_32px.png --name fox --fps 6 \\
        --anims idle_front,idle_back,idle_right,idle_left \\
        --res-dir res://assets/sprites

Godot에는 시트 PNG와 .tres를 같은 폴더(--res-dir 경로)에 복사하면 된다.
"""
import argparse
from pathlib import Path

from PIL import Image


def export_tres(sheet_path: str | Path, cell_size: int | None = None,
                name: str | None = None, fps: float = 5.0,
                anims: list[str] | None = None,
                res_dir: str = "res://assets/sprites") -> Path:
    """시트 PNG 옆에 같은 이름의 .tres 생성.

    cell_size: 셀 한 변 px. 생략 시 파일명 '_(N)px' 접미사에서 추론.
    anims: 행별 애니메이션 이름 목록. 생략 시 row_0, row_1, ...
           행 수보다 적으면 나머지는 row_N으로 채움.
    """
    sheet_path = Path(sheet_path)
    img = Image.open(sheet_path).convert("RGBA")

    if cell_size is None:
        stem_parts = sheet_path.stem.rsplit("_", 1)
        if len(stem_parts) == 2 and stem_parts[1].endswith("px"):
            cell_size = int(stem_parts[1][:-2])
        else:
            raise ValueError("cell_size를 지정하세요 (파일명에서 추론 실패)")
    if img.width % cell_size or img.height % cell_size:
        raise ValueError(f"시트 {img.size}가 셀 {cell_size}px로 나누어떨어지지 않음")

    cols = img.width // cell_size
    rows = img.height // cell_size
    name = name or sheet_path.stem
    tex_path = f"{res_dir.rstrip('/')}/{sheet_path.name}"

    # 빈 셀(완전 투명)은 프레임에서 제외
    def cell_empty(r: int, c: int) -> bool:
        box = (c * cell_size, r * cell_size,
               (c + 1) * cell_size, (r + 1) * cell_size)
        return img.crop(box).getbbox() is None

    row_frames: list[list[tuple[int, int]]] = []
    for r in range(rows):
        frames = [(r, c) for c in range(cols) if not cell_empty(r, c)]
        if frames:
            row_frames.append(frames)

    anims = list(anims or [])
    while len(anims) < len(row_frames):
        anims.append(f"row_{len(anims)}")

    # sub_resource: 셀마다 AtlasTexture
    subs, sub_ids = [], {}
    for i, (r, c) in enumerate(
            (rc for frames in row_frames for rc in frames), start=1):
        sid = f"AtlasTexture_{i}"
        sub_ids[(r, c)] = sid
        subs.append(
            f'[sub_resource type="AtlasTexture" id="{sid}"]\n'
            f'atlas = ExtResource("1_sheet")\n'
            f'region = Rect2({c * cell_size}, {r * cell_size}, '
            f'{cell_size}, {cell_size})\n')

    anim_entries = []
    for anim_name, frames in zip(anims, row_frames):
        frame_dicts = ", ".join(
            f'{{"duration": 1.0, "texture": SubResource("{sub_ids[rc]}")}}'
            for rc in frames)
        anim_entries.append(
            f'{{"frames": [{frame_dicts}], "loop": true, '
            f'"name": &"{anim_name}", "speed": {fps}}}')

    tres = (
        f'[gd_resource type="SpriteFrames" load_steps={len(subs) + 2} format=3]\n\n'
        f'[ext_resource type="Texture2D" path="{tex_path}" id="1_sheet"]\n\n'
        + "\n".join(subs)
        + '\n[resource]\nanimations = [' + ", ".join(anim_entries) + ']\n'
    )
    out = sheet_path.with_suffix(".tres")
    out.write_text(tres, encoding="utf-8")
    total = sum(len(f) for f in row_frames)
    print(f"[godot] {out.name}: {len(row_frames)}애니메이션 {total}프레임 "
          f"(텍스처 {tex_path})")
    return out


def main():
    ap = argparse.ArgumentParser(description="시트 PNG → Godot SpriteFrames .tres")
    ap.add_argument("sheet", help="시트 PNG 경로 (예: outputs/fox_32px.png)")
    ap.add_argument("--cell-size", type=int, default=None,
                    help="셀 크기 px (기본: 파일명 _Npx에서 추론)")
    ap.add_argument("--name", default=None)
    ap.add_argument("--fps", type=float, default=5.0)
    ap.add_argument("--anims", default=None,
                    help="행별 애니메이션 이름 (쉼표 구분, 예: idle_front,idle_back)")
    ap.add_argument("--res-dir", default="res://assets/sprites",
                    help="Godot 프로젝트 내 배치 경로 (기본: res://assets/sprites)")
    a = ap.parse_args()
    export_tres(a.sheet, a.cell_size, a.name, a.fps,
                a.anims.split(",") if a.anims else None, a.res_dir)


if __name__ == "__main__":
    main()
