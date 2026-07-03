"""SDXL txt2img 워크플로 JSON 빌더."""
import random

DEFAULT_CHECKPOINT = "pixelArtDiffusionXL_spriteShaper.safetensors"

SHEET_PROMPT_TEMPLATE = (
    "pixel art sprite sheet, {subject}, "
    "4 views of the same character in a 2x2 grid: front view, back view, left side view, right side view, "
    "full body, centered in each cell, plain white background, consistent character design"
)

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
) -> dict:
    if seed is None:
        seed = random.randint(0, 2**32 - 1)
    return {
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
                         "model": ["1", 0], "positive": ["2", 0],
                         "negative": ["3", 0], "latent_image": ["4", 0]}},
        "6": {"class_type": "VAEDecode",
              "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
        "7": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": "spriteforge", "images": ["6", 0]}},
    }
