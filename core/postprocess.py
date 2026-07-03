"""후처리: 배경 제거 → 그리드 분할 → 다운스케일·양자화 → 시트 조립."""
import io

from PIL import Image


def remove_background(png_bytes: bytes, tol: int = 40,
                      tol_loose: int = 120) -> Image.Image:
    """크로마키 배경 제거: 테두리 최빈색 추정 → 허용오차 마스크 →
    가장자리 연결 성분만 제거 (캐릭터 내부의 비슷한 색은 보호).

    tol_loose: 배경에 인접·연결된 안티앨리어싱 혼합 픽셀(프린지)까지
    전파 제거하는 느슨한 임계값. 캐릭터 내부는 배경과 연결되지 않아 안전.

    rembg는 단색(마젠타) 배경 시트에서 전체를 배경으로 오판해 배제함 (2026-07-03 실측).
    """
    import numpy as np
    from scipy import ndimage

    img = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
    arr = np.asarray(img).astype(np.int16)
    rgb = arr[..., :3]

    border = np.concatenate([
        rgb[:8].reshape(-1, 3), rgb[-8:].reshape(-1, 3),
        rgb[:, :8].reshape(-1, 3), rgb[:, -8:].reshape(-1, 3),
    ])
    colors, counts = np.unique(border, axis=0, return_counts=True)
    bg = colors[counts.argmax()]

    near_bg = (np.abs(rgb - bg) <= tol).all(axis=-1)
    labels, n = ndimage.label(near_bg)
    edge_labels = np.unique(np.concatenate([
        labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    bg_mask = np.isin(labels, edge_labels[edge_labels != 0])

    # 프린지 제거: 배경 영역에서 시작해 느슨한 오차 안에서 연결된 픽셀로 전파
    loose = (np.abs(rgb - bg) <= tol_loose).all(axis=-1)
    bg_mask = ndimage.binary_propagation(bg_mask, mask=loose | bg_mask)

    out = np.asarray(img).copy()
    out[..., 3] = np.where(bg_mask, 0, 255)
    return Image.fromarray(out)


def remove_background_rembg(png_bytes: bytes) -> Image.Image:
    from rembg import remove  # 임포트가 느려서 지연 로드
    out = remove(png_bytes)
    return Image.open(io.BytesIO(out)).convert("RGBA")


def detect_sprites(img: Image.Image, min_area: float = 0.002,
                   merge_dist: float = 0.006) -> list[Image.Image]:
    """알파 연결성분으로 캐릭터 검출 → 행 우선 정렬된 크롭 목록 (MVP②).

    merge_dist(이미지 폭 비율)만큼 팽창시켜 라벨링하므로
    분리된 파츠(들고 있는 검 등)가 가까우면 같은 스프라이트로 묶임.
    """
    import numpy as np
    from scipy import ndimage

    alpha = np.asarray(img.getchannel("A")) > 128
    r = max(1, int(img.width * merge_dist))
    grouped = ndimage.binary_dilation(alpha, iterations=r)
    labels, n = ndimage.label(grouped)

    boxes = []
    for sl in ndimage.find_objects(labels):
        y0, y1 = sl[0].start, sl[0].stop
        x0, x1 = sl[1].start, sl[1].stop
        if alpha[sl].sum() < min_area * img.width * img.height:
            continue  # 노이즈 조각 제거
        boxes.append((x0, y0, x1, y1))

    # 행 우선 정렬: y중심이 박스 중간높이 이내면 같은 행
    boxes.sort(key=lambda b: (b[1] + b[3]) / 2)
    rows_out, cur, cur_y = [], [], None
    for b in boxes:
        yc = (b[1] + b[3]) / 2
        if cur and abs(yc - cur_y) > (b[3] - b[1]) / 2:
            rows_out.append(sorted(cur, key=lambda b: b[0]))
            cur = []
        cur.append(b)
        cur_y = yc
    if cur:
        rows_out.append(sorted(cur, key=lambda b: b[0]))
    return [img.crop(b) for row in rows_out for b in row]


def split_grid(img: Image.Image, rows: int, cols: int) -> list[Image.Image]:
    """MVP①: 균등 그리드 단순 분할. 정렬 고도화는 MVP②."""
    w, h = img.size
    cw, ch = w // cols, h // rows
    return [
        img.crop((c * cw, r * ch, (c + 1) * cw, (r + 1) * ch))
        for r in range(rows) for c in range(cols)
    ]


def cell_to_sprite(cell: Image.Image, size: int) -> Image.Image:
    """셀 하나를 목표 규격으로: 내용 크롭 → 다운스케일 → 중앙 배치.
    양자화는 시트 조립 후 한 번에 (공유 팔레트)."""
    bbox = cell.getbbox()
    if bbox:
        cell = cell.crop(bbox)
    # 비율 유지하며 size 안에 맞춤
    cell.thumbnail((size, size), Image.NEAREST)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.paste(cell, ((size - cell.width) // 2, (size - cell.height) // 2))
    return canvas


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
