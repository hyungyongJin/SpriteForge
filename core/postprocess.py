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


def remove_background_auto(png_bytes: bytes, tol: int = 40) -> Image.Image:
    """화풍에 따라 프린지 전파 강도를 자동 선택.

    tol_loose=120은 픽셀아트(경계 선명)의 중간혼합 프린지까지 제거하지만,
    페인터리처럼 명암이 부드러운 그림에서는 캐릭터 내부까지 파고들어
    침식함 (실측: 불투명 21% → 6%). 제거 결과가 비정상적으로 적으면
    침식으로 판단하고 약한 전파(50)로 재시도.
    """
    import numpy as np

    hard = remove_background(png_bytes, tol, tol_loose=120)
    frac = (np.asarray(hard.getchannel("A")) > 128).mean()
    if frac >= 0.08:
        return hard
    soft = remove_background(png_bytes, tol, tol_loose=50)
    soft_frac = (np.asarray(soft.getchannel("A")) > 128).mean()
    return soft if soft_frac > frac * 1.5 else hard


BG_RGB = {"magenta": (255, 0, 255), "green": (0, 255, 0)}


def flatten_ref(png_bytes: bytes, bg: str = "magenta") -> bytes:
    """참조 이미지의 투명 영역을 크로마키 색으로 합성.

    ComfyUI LoadImage는 투명을 검정으로 깔아서 IPAdapter가 '어두운 배경'을
    학습 → 생성물 배경까지 어두워짐 (실측). 키 색으로 깔면 배경 지시를 강화.
    """
    img = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
    canvas = Image.new("RGBA", img.size, BG_RGB.get(bg, (255, 0, 255)) + (255,))
    canvas.alpha_composite(img)
    buf = io.BytesIO()
    canvas.convert("RGB").save(buf, "PNG")
    return buf.getvalue()


def pick_bg(ref_png: bytes) -> str:
    """참조 캐릭터의 색 분포로 충돌이 적은 크로마키 색을 선택.

    마젠타·핑크·보라 계열 옷 → green, 초록 계열 옷 → magenta.
    어두운 팔레트(IPAdapter가 배경을 어둡게 끌고 감)도 green이 안전
    (실측: 어두운 옷 + magenta 키 = 침식, green 키 = 정상).
    """
    import numpy as np

    img = Image.open(io.BytesIO(ref_png)).convert("RGBA")
    arr = np.asarray(img).astype(int)
    op = arr[..., 3] > 128
    if not op.any():
        return "magenta"
    r, g, b = (arr[..., i][op] for i in range(3))
    magenta_like = ((r > 130) & (b > 100) & (g < r - 30)).mean()
    green_like = ((g > 110) & (g > r + 20) & (g > b + 20)).mean()
    dark = ((r + g + b) < 210).mean()
    # 마젠타 충돌(비슷한 옷색 or 어두운 팔레트)이 크면 green
    if magenta_like + dark * 0.5 > green_like:
        return "green"
    return "magenta"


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

    thresh = min_area * img.width * img.height
    boxes, smalls = [], []
    for sl in ndimage.find_objects(labels):
        y0, y1 = sl[0].start, sl[0].stop
        x0, x1 = sl[1].start, sl[1].stop
        area = alpha[sl].sum()
        if area >= thresh:
            boxes.append([x0, y0, x1, y1])
        elif area >= 30:  # 진짜 노이즈(수십 px 미만)는 버림
            smalls.append((x0, y0, x1, y1))

    if not boxes:
        return []

    # 소품 조각(분리된 무기 등)은 버리지 않고 가장 가까운 스프라이트에 귀속
    attach_limit = img.width * 0.06
    for s in smalls:
        sc = ((s[0] + s[2]) / 2, (s[1] + s[3]) / 2)
        def gap(b):
            dx = max(b[0] - sc[0], 0, sc[0] - b[2])
            dy = max(b[1] - sc[1], 0, sc[1] - b[3])
            return (dx * dx + dy * dy) ** 0.5
        nearest = min(boxes, key=gap)
        if gap(nearest) <= attach_limit:
            nearest[0] = min(nearest[0], s[0])
            nearest[1] = min(nearest[1], s[1])
            nearest[2] = max(nearest[2], s[2])
            nearest[3] = max(nearest[3], s[3])

    # 행 우선 정렬: 중앙 높이 편차가 중앙값 높이의 절반 이내면 같은 행
    med_h = sorted(b[3] - b[1] for b in boxes)[len(boxes) // 2]
    boxes.sort(key=lambda b: (b[1] + b[3]) / 2)
    rows_out, cur, cur_y = [], [], None
    for b in boxes:
        yc = (b[1] + b[3]) / 2
        if cur and abs(yc - cur_y) > med_h / 2:
            rows_out.append(sorted(cur, key=lambda b: b[0]))
            cur = []
        cur.append(b)
        cur_y = yc
    if cur:
        rows_out.append(sorted(cur, key=lambda b: b[0]))
    return [img.crop(tuple(b)) for row in rows_out for b in row]


def split_grid(img: Image.Image, rows: int, cols: int) -> list[Image.Image]:
    """MVP①: 균등 그리드 단순 분할. 정렬 고도화는 MVP②."""
    w, h = img.size
    cw, ch = w // cols, h // rows
    return [
        img.crop((c * cw, r * ch, (c + 1) * cw, (r + 1) * ch))
        for r in range(rows) for c in range(cols)
    ]


def cells_to_sprites(cells: list[Image.Image], size: int,
                     resample=Image.BOX) -> list[Image.Image]:
    """검출된 셀들을 목표 규격 스프라이트로 일괄 변환.

    - 전체 셀에 **동일 배율** 적용: 포즈별 상대 크기 유지 (프레임 전환 시
      캐릭터가 커졌다 작아졌다 하지 않도록)
    - **바닥 중앙 정렬**: 게임 스프라이트 관례 (발 위치 고정)
    - BOX(영역 평균) 다운스케일: NEAREST는 얇은 선(검·지팡이)이 복불복으로
      소실됨. 픽셀화는 양자화가 담당
    - 양자화는 시트 조립 후 한 번에 (공유 팔레트)
    """
    cropped = []
    for c in cells:
        bbox = c.getbbox()
        cropped.append(c.crop(bbox) if bbox else c)
    max_dim = max(max(c.width, c.height) for c in cropped)
    scale = size / max_dim

    sprites = []
    for c in cropped:
        w = max(1, round(c.width * scale))
        h = max(1, round(c.height * scale))
        small = _resize_premultiplied(c, w, h, resample)
        canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        canvas.paste(small, ((size - w) // 2, size - h))
        sprites.append(canvas)
    return sprites


def _resize_premultiplied(img: Image.Image, w: int, h: int,
                          resample=Image.BOX) -> Image.Image:
    """알파 프리멀티플라이 다운스케일 — 투명 픽셀의 잔여 RGB(배경색)가
    가장자리에 섞이는 것을 방지. 알파는 128 기준 이진화 (픽셀아트 관례)."""
    import numpy as np

    arr = np.asarray(img.convert("RGBA")).astype(np.float32)
    a = arr[..., 3:4] / 255.0
    pre = Image.fromarray((arr[..., :3] * a).astype("uint8"))
    alpha = Image.fromarray(arr[..., 3].astype("uint8"))

    pre_s = np.asarray(pre.resize((w, h), resample)).astype(np.float32)
    a_s = np.asarray(alpha.resize((w, h), resample)).astype(np.float32) / 255.0

    out = np.zeros((h, w, 4), dtype=np.uint8)
    mask = a_s >= 0.5
    with np.errstate(divide="ignore", invalid="ignore"):
        rgb = np.clip(pre_s / a_s[..., None], 0, 255)
    out[..., :3][mask] = rgb[mask].astype(np.uint8)
    out[..., 3] = mask * 255
    return Image.fromarray(out)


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
