"""후처리: 배경 제거 → 그리드 분할 → 다운스케일·양자화 → 시트 조립."""
import io

from PIL import Image


def remove_background(png_bytes: bytes) -> Image.Image:
    from rembg import remove  # 임포트가 느려서 지연 로드
    out = remove(png_bytes)
    return Image.open(io.BytesIO(out)).convert("RGBA")


def split_grid(img: Image.Image, rows: int, cols: int) -> list[Image.Image]:
    """MVP①: 균등 그리드 단순 분할. 정렬 고도화는 MVP②."""
    w, h = img.size
    cw, ch = w // cols, h // rows
    return [
        img.crop((c * cw, r * ch, (c + 1) * cw, (r + 1) * ch))
        for r in range(rows) for c in range(cols)
    ]


def cell_to_sprite(cell: Image.Image, size: int, colors: int = 32) -> Image.Image:
    """셀 하나를 목표 규격 스프라이트로: 내용 크롭 → 다운스케일 → 팔레트 양자화."""
    bbox = cell.getbbox()
    if bbox:
        cell = cell.crop(bbox)
    # 비율 유지하며 size 안에 맞춤
    cell.thumbnail((size, size), Image.NEAREST)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.paste(cell, ((size - cell.width) // 2, (size - cell.height) // 2))
    return quantize_rgba(canvas, colors)


def quantize_rgba(img: Image.Image, colors: int) -> Image.Image:
    """알파를 보존하며 RGB만 팔레트 양자화."""
    alpha = img.getchannel("A")
    rgb = img.convert("RGB").quantize(colors=colors, method=Image.MEDIANCUT)
    out = rgb.convert("RGBA")
    out.putalpha(alpha)
    return out


def assemble_sheet(sprites: list[Image.Image], cols: int) -> Image.Image:
    size = sprites[0].width
    rows = (len(sprites) + cols - 1) // cols
    sheet = Image.new("RGBA", (cols * size, rows * size), (0, 0, 0, 0))
    for i, s in enumerate(sprites):
        sheet.paste(s, ((i % cols) * size, (i // cols) * size))
    return sheet
