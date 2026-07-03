"""SDXL txt2img 워크플로 JSON 빌더."""
import random
import time

DEFAULT_CHECKPOINT = "pixelArtDiffusionXL_spriteShaper.safetensors"

SHEET_PROMPT_TEMPLATE = (
    "pixel art sprite sheet, {subject}, "
    "4 views of the same character in a 2x2 grid: front view, back view, left side view, right side view, "
    "full body, centered in each cell, flat magenta background, consistent character design"
)

CHAR_PROMPT_TEMPLATE = (
    "pixel art, {subject}, single character, front view, idle standing pose, "
    "full body, centered, flat magenta background"
)

IPADAPTER_MODEL = "ip-adapter_sdxl.bin"
CLIP_VISION_MODEL = "ViT-bigG-14-laion2B-39B-b160k.safetensors"

DEFAULT_NEGATIVE = (
    "blurry, realistic, photo, 3d render, text, watermark, signature, "
    "cropped, cut off, multiple characters overlapping, inconsistent design"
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
) -> dict:
    """ref_image: 업로드된 참조 이미지 파일명 → IPAdapter로 정체성 주입."""
    if seed is None:
        seed = random.randint(0, 2**32 - 1)
    model_src = ["1", 0]
    extra = {}
    if ref_image:
        model_src = ["13", 0]
        extra = {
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
                         "model": model_src, "positive": ["2", 0],
                         "negative": ["3", 0], "latent_image": ["4", 0]}},
        "6": {"class_type": "VAEDecode",
              "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
        "7": {"class_type": "SaveImage",
              # 타임스탬프로 SaveImage 캐시를 무효화 — 동일 seed 재실행 시
              # outputs가 비는 문제 방지
              "inputs": {"filename_prefix": f"spriteforge_{int(time.time())}",
                         "images": ["6", 0]}},
    }
