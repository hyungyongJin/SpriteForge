"""SDXL txt2img 워크플로 JSON 빌더."""
import random
import time

DEFAULT_CHECKPOINT = "pixelArtDiffusionXL_spriteShaper.safetensors"

SHEET_PROMPT_TEMPLATE = (
    "pixel art sprite sheet, {subject}, "
    "4 views of the same character in a 2x2 grid: front view, back view, left side view, right side view, "
    "full body, centered in each cell, (flat solid {bg} background:1.3), consistent character design"
)

CHAR_PROMPT_TEMPLATE = (
    "pixel art, {subject}, single character, front view, idle standing pose, "
    "full body, centered, (flat solid {bg} background:1.3)"
)

# 크로마키 키 색 — 캐릭터 옷 색과 겹치면 통째로 지워지므로 선택 가능해야 함
BG_COLORS = ["magenta", "green"]


# 사용자가 묘사 칸에 스타일·구도 문구까지 붙여넣는 경우가 흔함 —
# 템플릿과 중복·충돌해 구도가 깨지므로 (실측: single character vs 2x2 grid 충돌
# → 배경 지시까지 무시됨) 쉼표 구분 조각 단위로 걸러낸다
_SUBJECT_NOISE = {
    "pixel art", "sprite sheet", "pixel art sprite sheet",
    "single character", "solo", "1girl", "1boy",
    "front view", "back view", "left side view", "right side view",
    "side view", "full body", "full body illustration", "centered",
    "centered in each cell", "standing", "idle", "idle pose",
    "idle standing pose", "standing idle pose",
    "anime concept art", "fantasy concept art", "concept art",
    "painterly style", "detailed digital painting",
    "consistent character design",
}


def clean_subject(subject: str) -> str:
    """묘사에서 템플릿 중복 문구 제거 (쉼표 조각이 노이즈와 일치하거나
    background를 언급하면 삭제)."""
    parts = []
    for seg in subject.split(","):
        s = seg.strip().strip(".")
        core = s.lower().strip("()")
        core = core.split(":")[0].strip("() ")  # (phrase:1.3) 가중치 제거
        if not s or core in _SUBJECT_NOISE or "background" in core:
            continue
        parts.append(s)
    return ", ".join(parts) if parts else subject.strip()


def negative_for_bg(bg: str, base: str | None = None) -> str:
    """배경 키 색이 옷으로 번지는 것(color bleed)을 막는 네거티브.

    배경색을 프롬프트에 지시하면 모델이 그 색을 의상에도 칠해버려
    크로마키가 캐릭터를 침식함 (마젠타·그린 모두 실측 재현).
    """
    base = base or DEFAULT_NEGATIVE
    return (f"{base}, {bg} clothing, {bg} dress, {bg} robe, {bg} armor, "
            f"{bg} outfit, character wearing {bg}")

IPADAPTER_MODEL = "ip-adapter_sdxl.bin"
CLIP_VISION_MODEL = "ViT-bigG-14-laion2B-39B-b160k.safetensors"
CONTROLNET_MODEL = "diffusion_pytorch_model_promax.safetensors"

DEFAULT_NEGATIVE = (
    "blurry, realistic, photo, 3d render, text, watermark, signature, "
    "cropped, cut off, multiple characters overlapping, inconsistent design, "
    # 설정화풍 참조 사용 시 의상 파츠 단품이 시트에 섞이는 것 방지
    "clothing parts, item chart, equipment breakdown, accessories sheet, "
    # 크로마키 전제: 배경은 반드시 단색 평면이어야 함
    "gradient background, background scenery, shaded background, "
    "magic particle effects floating in background"
)


def build_txt2img(
    prompt: str,
    negative: str = DEFAULT_NEGATIVE,
    checkpoint: str = DEFAULT_CHECKPOINT,
    width: int = 1024,
    height: int = 1024,
    steps: int = 25,
    cfg: float = 7.0,
    seed: int | None = None,
    ref_image: str | None = None,
    ref_weight: float = 0.4,
    pose_image: str | None = None,
    pose_strength: float = 0.7,
) -> dict:
    """ref_image: 업로드된 참조 이미지 파일명 → IPAdapter로 정체성 주입.
    pose_image: 업로드된 스케치 파일명 → ProMax ControlNet(scribble)로 포즈 지정."""
    if seed is None:
        seed = random.randint(0, 2**32 - 1)
    model_src = ["1", 0]
    pos_src, neg_src = ["2", 0], ["3", 0]
    extra = {}
    if pose_image:
        pos_src, neg_src = ["23", 0], ["23", 1]
        extra |= {
            "20": {"class_type": "LoadImage",
                   "inputs": {"image": pose_image}},
            "21": {"class_type": "ControlNetLoader",
                   "inputs": {"control_net_name": CONTROLNET_MODEL}},
            "22": {"class_type": "SetUnionControlNetType",
                   "inputs": {"control_net": ["21", 0],
                              "type": "hed/pidi/scribble/ted"}},
            "23": {"class_type": "ControlNetApplyAdvanced",
                   "inputs": {"positive": ["2", 0], "negative": ["3", 0],
                              "control_net": ["22", 0], "image": ["20", 0],
                              "strength": pose_strength,
                              "start_percent": 0.0, "end_percent": 1.0,
                              "vae": ["1", 2]}},
        }
    if ref_image:
        model_src = ["13", 0]
        extra |= {
            "10": {"class_type": "LoadImage",
                   "inputs": {"image": ref_image}},
            "11": {"class_type": "IPAdapterModelLoader",
                   "inputs": {"ipadapter_file": IPADAPTER_MODEL}},
            "12": {"class_type": "CLIPVisionLoader",
                   "inputs": {"clip_name": CLIP_VISION_MODEL}},
            "13": {"class_type": "IPAdapterAdvanced",
                   "inputs": {"model": ["1", 0], "ipadapter": ["11", 0],
                              "clip_vision": ["12", 0], "image": ["10", 0],
                              "weight": ref_weight, "weight_type": "linear",
                              "combine_embeds": "concat",
                              "start_at": 0.0, "end_at": 1.0,
                              "embeds_scaling": "V only"}},
        }
    return extra | {
        "1": {"class_type": "CheckpointLoaderSimple",
              "inputs": {"ckpt_name": checkpoint}},
        "2": {"class_type": "CLIPTextEncode",
              "inputs": {"text": prompt, "clip": ["1", 1]}},
        "3": {"class_type": "CLIPTextEncode",
              "inputs": {"text": negative, "clip": ["1", 1]}},
        "4": {"class_type": "EmptyLatentImage",
              "inputs": {"width": width, "height": height, "batch_size": 1}},
        "5": {"class_type": "KSampler",
              "inputs": {"seed": seed, "steps": steps, "cfg": cfg,
                         "sampler_name": "euler", "scheduler": "normal",
                         "denoise": 1.0,
                         "model": model_src, "positive": pos_src,
                         "negative": neg_src, "latent_image": ["4", 0]}},
        "6": {"class_type": "VAEDecode",
              "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
        "7": {"class_type": "SaveImage",
              # 타임스탬프로 SaveImage 캐시를 무효화 — 동일 seed 재실행 시
              # outputs가 비는 문제 방지
              "inputs": {"filename_prefix": f"spriteforge_{int(time.time())}",
                         "images": ["6", 0]}},
    }
