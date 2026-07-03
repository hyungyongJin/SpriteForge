"""SpriteForge Gradio GUI.

실행:  python3 -m gui.app   (http://127.0.0.1:7860)

1단계: 참조 캐릭터 생성 (도트/일러스트 스타일 선택)
2단계: 참조·포즈로 스프라이트 시트 생성 → 셀 선별 → 시트 재조립·저장
서버: 생성 중에만 ComfyUI 유지, GUI 종료 시 자동 셧다운 (수동 버튼도 제공)
"""
import atexit
import io
import time
from pathlib import Path

import gradio as gr
from PIL import Image

from core.comfy_client import ComfyClient
from core.workflow import (build_txt2img, SHEET_PROMPT_TEMPLATE,
                           CHAR_PROMPT_TEMPLATE, DEFAULT_CHECKPOINT,
                           negative_for_bg, clean_subject)
from core import postprocess as pp
from core import server
from core.pipeline import write_meta, output_dir
from core.godot_export import export_tres

HOST = "http://127.0.0.1:8188"

STYLES = {
    "도트 (픽셀아트)": {
        "checkpoint": DEFAULT_CHECKPOINT,
        "template": CHAR_PROMPT_TEMPLATE,
    },
    # Illustrious는 Danbooru 태그 학습 — 자연어("flat magenta background")는
    # 무시하고 회색 그라데이션을 그림. 부루 태그로 지시해야 함 (실측 검증)
    # magenta는 부루 태그가 아니라 pink로 치환
    "애니 일러스트": {
        "checkpoint": "Illustrious-XL-v0.1.safetensors",
        "template": ("anime concept art, {subject}, solo, full body, "
                     "front view, standing, (simple background:1.2), "
                     "({bg} background:1.3)"),
        "bg_map": {"magenta": "pink"},
    },
    # 캐릭터 선택창 등 배경째 쓰는 용도 — 배경 제거·크로마키 배경 없음.
    # 부드러운 명암이라 크로마키가 캐릭터를 침식하기도 함 (실측)
    "반실사 원화 (배경 유지)": {
        "checkpoint": "sd_xl_base_1.0.safetensors",
        "template": ("fantasy concept art, painterly style, {subject}, "
                     "single character, full body, front view, standing idle "
                     "pose, centered, detailed digital painting, "
                     "simple dark atmospheric background"),
        "remove_bg": False,
    },
}


def _stem(subject: str) -> str:
    words = "_".join(subject.split()[:4])
    return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in words)


def _generate(workflow: dict) -> bytes:
    server.ensure_up(HOST)
    client = ComfyClient(HOST)
    pid = client.queue(workflow)
    return client.fetch_images(client.wait(pid))[0]


def _upload(path: str) -> str:
    server.ensure_up(HOST)
    p = Path(path)
    return ComfyClient(HOST).upload_image(p.read_bytes(), p.name)


# ---------- 1단계: 참조 캐릭터 ----------

def gen_reference(style: str, subject: str, seed: float, bg: str,
                  progress=gr.Progress()):
    if not subject.strip():
        raise gr.Error("캐릭터 묘사를 입력하세요")
    cfg = STYLES[style]
    subject = clean_subject(subject)
    bg_word = cfg.get("bg_map", {}).get(bg, bg)
    prompt = cfg["template"].format(subject=subject, bg=bg_word)
    seed_i = None if seed < 0 else int(seed)

    progress(0.1, desc="생성 중 (서버 기동 포함 최대 수 분)")
    negative = negative_for_bg(bg_word) if cfg.get("remove_bg", True) else None
    wf = build_txt2img(prompt, checkpoint=cfg["checkpoint"], seed=seed_i,
                       **({"negative": negative} if negative else {}))
    raw = _generate(wf)

    out = output_dir() / f"{_stem(subject)}_char_{int(time.time())}.png"
    if cfg.get("remove_bg", True):
        progress(0.7, desc="배경 제거·캐릭터 추출")
        nobg = pp.remove_background_auto(raw)
        cells = pp.detect_sprites(nobg)
        if not cells:
            raise gr.Error("캐릭터 검출 실패 — 옷 색이 배경 키 색과 겹치면 "
                           "배경 키 색을 바꿔보세요 (마젠타↔그린)")
        best = max(cells, key=lambda c: c.width * c.height)
    else:
        best = Image.open(io.BytesIO(raw)).convert("RGBA")  # 배경째 사용
    best.save(out)
    out.with_name(out.stem + "_raw.png").write_bytes(raw)  # 원본도 보존
    write_meta(out, wf, mode="single", style=style)
    # 참조 경로·캐릭터 묘사를 2단계 탭에 자동 전달
    return best, str(out), gr.update(value=str(out)), gr.update(value=subject)


# ---------- 2단계: 스프라이트 시트 ----------

def gen_sheet(subject: str, ref_path: str, pose_img, ref_weight: float,
              pose_strength: float, size: int, colors: int,
              seed: float, godot: bool, bg: str, progress=gr.Progress()):
    if not subject.strip():
        raise gr.Error("캐릭터 묘사를 입력하세요")
    subject = clean_subject(subject)
    seed_i = None if seed < 0 else int(seed)

    kwargs = {}
    if ref_path and Path(ref_path).is_file():
        ref_bytes = Path(ref_path).read_bytes()
        if bg == "auto":
            bg = pp.pick_bg(ref_bytes)
            gr.Info(f"배경 키 색 자동 선택: {bg}")
        server.ensure_up(HOST)
        kwargs["ref_image"] = ComfyClient(HOST).upload_image(
            pp.flatten_ref(ref_bytes, bg), Path(ref_path).name)
        kwargs["ref_weight"] = ref_weight
    elif bg == "auto":
        bg = "magenta"
    prompt = SHEET_PROMPT_TEMPLATE.format(subject=subject, bg=bg)
    if pose_img is not None:
        tmp = output_dir() / "_pose_upload.png"
        Image.fromarray(pose_img).save(tmp)
        kwargs["pose_image"] = _upload(str(tmp))
        kwargs["pose_strength"] = pose_strength

    progress(0.1, desc="생성 중 (서버 기동 포함 최대 수 분)")
    wf = build_txt2img(prompt, negative=negative_for_bg(bg),
                       seed=seed_i, **kwargs)
    raw = _generate(wf)
    progress(0.6, desc="배경 제거")
    nobg = pp.remove_background_auto(raw)
    progress(0.8, desc="스프라이트 검출")
    cells = pp.detect_sprites(nobg)
    if not cells:
        raise gr.Error("스프라이트 검출 실패 — 옷 색이 배경 키 색과 겹치면 "
                       "배경 키 색을 바꾸고, 아니면 시드를 바꿔보세요")

    preview_sprites = pp.cells_to_sprites(cells, int(size))
    gallery = [(s.resize((s.width * 4, s.height * 4), Image.NEAREST), f"{i}")
               for i, s in enumerate(preview_sprites)]
    keep = [str(i) for i in range(len(cells))]
    raw_img = Image.open(io.BytesIO(raw))
    # 시트는 선별 후 조립 — 우선 전체로 초기 시트 생성
    sheet_img, sheet_path, tres_path = assemble(
        cells, keep, subject, int(size), int(colors), godot)
    write_meta(Path(sheet_path), wf, mode="sheet", size=int(size),
               colors=int(colors), sprites=len(cells),
               ref=ref_path or None, ref_weight=ref_weight if ref_path else None,
               pose_strength=pose_strength if pose_img is not None else None)
    return (raw_img, gallery, cells,
            gr.update(choices=keep, value=keep),
            sheet_img, sheet_path, tres_path)


def assemble(cells: list, keep: list[str], subject: str, size: int,
             colors: int, godot: bool = False):
    """선택된 셀만으로 배율을 다시 계산해 시트 조립 — 대형 오검출 셀을
    제외하면 나머지가 규격을 온전히 활용하도록."""
    chosen = [cells[int(i)] for i in keep] if keep else cells
    if not chosen:
        raise gr.Error("최소 1개 셀을 선택하세요")
    sprites = pp.cells_to_sprites(chosen, size)
    cols = min(4, len(sprites))
    sheet = pp.quantize_rgba(pp.assemble_sheet(sprites, cols), int(colors))
    out = output_dir() / f"{_stem(subject)}_{size}px_{int(time.time())}.png"
    sheet.save(out)
    tres = str(export_tres(out, size)) if godot else None
    preview = sheet.resize((sheet.width * 4, sheet.height * 4), Image.NEAREST)
    return preview, str(out), tres


def reassemble(cells: list, keep: list[str], subject: str, size: float,
               colors: float, godot: bool):
    if not cells:
        raise gr.Error("먼저 시트를 생성하세요")
    return assemble(cells, keep, subject, int(size), int(colors), godot)


def stop_server():
    server.shutdown()
    return "서버 종료됨"


# ---------- UI ----------

with gr.Blocks(title="SpriteForge") as app:
    gr.Markdown("# SpriteForge — 프롬프트 → 스프라이트 시트")

    with gr.Tab("1단계: 참조 캐릭터"):
        with gr.Row():
            with gr.Column():
                style = gr.Radio(list(STYLES), value=list(STYLES)[0],
                                 label="스타일")
                subj1 = gr.Textbox(
                    label="캐릭터 묘사 (영어)",
                    placeholder="green slime monster wearing a red wizard hat",
                    info="외형 특징만 쓰세요 (색·장비·체형). 배경·구도·스타일은 "
                         "도구가 자동으로 붙입니다")
                seed1 = gr.Number(value=-1, label="시드 (-1 = 랜덤)", precision=0)
                bg1 = gr.Radio(["magenta", "green"], value="magenta",
                               label="배경 키 색",
                               info="옷이 마젠타·핑크·보라 계열이면 green으로 "
                                    "— 옷 색과 겹치면 캐릭터가 지워집니다")
                btn1 = gr.Button("참조 캐릭터 생성", variant="primary")
            with gr.Column():
                ref_view = gr.Image(label="참조 캐릭터", type="pil")
                ref_path_box = gr.Textbox(label="저장 경로", interactive=False)

    with gr.Tab("2단계: 스프라이트 시트"):
        with gr.Row():
            with gr.Column(scale=1):
                subj2 = gr.Textbox(
                    label="캐릭터 묘사 (영어) — 1단계에서 자동 입력됨",
                    info="1단계와 같은 묘사를 유지하세요. 참조 이미지(외형)와 "
                         "프롬프트가 같은 방향이어야 정체성이 유지됩니다. "
                         "색·핵심 특징 위주로 짧게, 스타일 단어(anime 등)는 넣지 마세요")
                ref_path_in = gr.Textbox(
                    label="참조 이미지 경로 (1단계에서 자동 입력, 비우면 미사용)")
                pose_in = gr.Image(label="포즈 스케치 (선택) — 흰 배경에 검은 선. "
                                         "스케치 비율이 실루엣을 지배하므로 캐릭터 체형대로 그릴 것",
                                   type="numpy",
                                   sources=["upload", "clipboard"])
                with gr.Row():
                    ref_w = gr.Slider(0.0, 1.0, value=0.4, step=0.05,
                                      label="참조 강도",
                                      info="0.4 권장. 높이면 정체성↑ 대신 "
                                           "0.6+는 시트가 한 캐릭터로 뭉개짐")
                    pose_s = gr.Slider(0.0, 1.5, value=0.7, step=0.05,
                                       label="포즈 강도",
                                       info="스케치 준수 정도")
                with gr.Row():
                    size_in = gr.Dropdown([32, 48, 64, 96, 128], value=32,
                                          label="스프라이트 크기(px)")
                    colors_in = gr.Slider(8, 64, value=32, step=4,
                                          label="팔레트 색 수")
                seed2 = gr.Number(value=-1, label="시드 (-1 = 랜덤)", precision=0)
                bg2 = gr.Radio(["auto", "magenta", "green"], value="auto",
                               label="배경 키 색",
                               info="auto: 참조 캐릭터 색을 분석해 충돌 없는 "
                                    "쪽 자동 선택 (어두운 옷·보라 계열 → green)")
                godot_chk = gr.Checkbox(value=True, label="Godot .tres도 생성")
                btn2 = gr.Button("시트 생성", variant="primary")
            with gr.Column(scale=2):
                raw_view = gr.Image(label="생성 원본 (1024px)", type="pil")
                cell_gallery = gr.Gallery(label="검출된 스프라이트 (×4 확대)",
                                          columns=6, height=220)
                keep_in = gr.CheckboxGroup(label="시트에 포함할 셀", choices=[])
                btn_re = gr.Button("선택 셀로 시트 재조립")
                sheet_view = gr.Image(label="최종 시트 (×4 미리보기)", type="pil")
                sheet_file = gr.File(label="시트 PNG 다운로드")
                tres_file = gr.File(label="Godot .tres 다운로드")

    with gr.Row():
        btn_stop = gr.Button("ComfyUI 서버 종료 (VRAM 반환)")
        server_msg = gr.Textbox(show_label=False, interactive=False, scale=2)

    cells_state = gr.State([])

    btn1.click(gen_reference, [style, subj1, seed1, bg1],
               [ref_view, ref_path_box, ref_path_in, subj2])
    btn2.click(gen_sheet,
               [subj2, ref_path_in, pose_in, ref_w, pose_s,
                size_in, colors_in, seed2, godot_chk, bg2],
               [raw_view, cell_gallery, cells_state, keep_in,
                sheet_view, sheet_file, tres_file])
    btn_re.click(reassemble,
                 [cells_state, keep_in, subj2, size_in, colors_in, godot_chk],
                 [sheet_view, sheet_file, tres_file])
    btn_stop.click(stop_server, [], [server_msg])

if __name__ == "__main__":
    # GUI 프로세스 종료 시에만 서버를 내림 (임포트 시 등록하면
    # 이 모듈을 임포트한 다른 프로세스가 끝날 때마다 서버가 죽는다)
    atexit.register(server.shutdown)
    # inbrowser: 실행하면 기본 브라우저 창이 자동으로 열림
    app.launch(server_name="127.0.0.1", server_port=7860, inbrowser=True)
