"""Build the local sd-cli commands for each edit. No network calls."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

OPERATIONS = ("scene", "body", "face", "photo", "upscale")
PROFILES = ("open", "restricted")
CONTROLS = ("off", "canny", "depth")

LONG_SIDE = 512


@dataclass(frozen=True)
class EnginePaths:
    sd_cli: str
    model: str
    inpaint_model: str
    vae: str
    ip_adapter: str
    clip_vision: str
    control_canny: str
    control_depth: str
    facefusion: str
    inswapper: str
    upscayl: str

    @classmethod
    def from_mapping(cls, raw: dict[str, str]) -> EnginePaths:
        return cls(
            sd_cli=raw.get("sd_cli", "sd-cli"),
            model=raw.get("model", "models/realistic-vision.safetensors"),
            inpaint_model=raw.get("inpaint_model", "models/realistic-vision-inpaint.safetensors"),
            vae=raw.get("vae", "models/vae-ft-mse-840000.safetensors"),
            ip_adapter=raw.get("ip_adapter", "models/ip-adapter-plus_sd15.safetensors"),
            clip_vision=raw.get("clip_vision", "models/clip-vision-h.safetensors"),
            control_canny=raw.get("control_canny", "models/control_canny_sd15.safetensors"),
            control_depth=raw.get("control_depth", "models/control_depth_sd15.safetensors"),
            facefusion=raw.get("facefusion", "facefusion.py"),
            inswapper=raw.get("inswapper", ""),
            upscayl=raw.get("upscayl", "upscayl-bin"),
        )


@dataclass(frozen=True)
class EditRequest:
    operation: str
    profile: str
    prompt: str
    negative: str
    strength: float
    cfg: float
    steps: int
    seed: int
    control: str
    control_strength: float
    face_strength: float
    lora_path: str
    lora_trigger: str
    lora_strength: float
    width: int
    height: int
    has_mask: bool
    has_reference: bool


def fit_size(width: int, height: int, long_side: int = LONG_SIDE) -> tuple[int, int]:
    """Fit an image inside a square of long_side, rounded to multiples of 64."""
    if width < 1 or height < 1:
        raise ValueError("image size must be positive")
    scale = long_side / float(max(width, height))
    fitted_w = max(64, int(round(width * scale / 64.0)) * 64)
    fitted_h = max(64, int(round(height * scale / 64.0)) * 64)
    return fitted_w, fitted_h


def clamp_request(raw: dict) -> EditRequest:
    """Copy a job payload into a validated request."""
    operation = str(raw.get("operation", "")).lower()
    if operation not in OPERATIONS:
        raise ValueError("operation must be scene, body, face, photo, or upscale")
    profile = str(raw.get("profile", "open")).lower()
    if profile not in PROFILES:
        raise ValueError("profile must be open or restricted")
    control = str(raw.get("control", "off")).lower()
    if control not in CONTROLS:
        raise ValueError("control must be off, canny, or depth")
    width, height = fit_size(int(raw.get("width", 512)), int(raw.get("height", 512)))
    return EditRequest(
        operation=operation,
        profile=profile,
        prompt=str(raw.get("prompt", "")).strip(),
        negative=str(raw.get("negative", "")).strip(),
        strength=_clamp(float(raw.get("strength", 0.3)), 0.05, 1.0),
        cfg=_clamp(float(raw.get("cfg", 5)), 1.0, 12.0),
        steps=int(_clamp(float(raw.get("steps", 28)), 1, 40)),
        seed=int(raw.get("seed", 0)),
        control=control,
        control_strength=_clamp(float(raw.get("control_strength", 0.7)), 0.0, 1.0),
        face_strength=_clamp(float(raw.get("face_strength", 0.6)), 0.0, 1.0),
        lora_path=str(raw.get("lora_path", "")).strip(),
        lora_trigger=str(raw.get("lora_trigger", "")).strip(),
        lora_strength=_clamp(float(raw.get("lora_strength", 0.8)), 0.0, 1.5),
        width=width,
        height=height,
        has_mask=bool(raw.get("has_mask")),
        has_reference=bool(raw.get("has_reference")),
    )


def validate_files(request: EditRequest) -> None:
    """Reject a job that is missing the picture the operation needs."""
    if request.operation in {"scene", "body"} and not request.has_mask:
        raise ValueError("Paint the area to replace before running a scene or body edit.")
    if request.operation == "face" and not request.has_reference:
        raise ValueError("Add a reference photo of the face to copy.")
    if request.operation != "upscale" and not request.prompt:
        raise ValueError("Write what should appear in the picture.")


def compose_prompt(request: EditRequest) -> str:
    """Put the LoRA trigger first. The rest is the operator's sentence."""
    if request.lora_trigger:
        return f"{request.lora_trigger}, {request.prompt}".strip(", ")
    return request.prompt


def resolve_lora(name: str, lora_dir: Path) -> str:
    """Keep a LoRA file inside the configured folder. An empty name means no LoRA."""
    cleaned = name.strip()
    if not cleaned:
        return ""
    root = lora_dir.resolve()
    candidate = (root / Path(cleaned).name).resolve()
    if not candidate.is_relative_to(root) or not candidate.is_file():
        raise ValueError("Put the LoRA file in the loras folder and use its file name.")
    return str(candidate)


def build_commands(
    request: EditRequest,
    paths: EnginePaths,
    input_path: str,
    mask_path: str,
    reference_path: str,
    output_path: str,
    swap_path: str = "",
) -> list[list[str]]:
    """Return the programs to run, in order. Paths are not executed here."""
    if request.operation == "upscale":
        return [[paths.upscayl, "-i", input_path, "-o", output_path, "-s", "2"]]
    if request.operation == "face" and request.profile == "restricted":
        return [
            [
                "python",
                paths.facefusion,
                "headless-run",
                "-s",
                reference_path,
                "-t",
                input_path,
                "-o",
                output_path,
                "--processors",
                "face_swapper",
                "face_enhancer",
            ]
        ]
    commands: list[list[str]] = []
    diffusion_input = input_path
    if request.operation == "face" and request.profile == "open" and paths.inswapper:
        swapped = swap_path or str(Path(output_path).with_name("swapped.png"))
        commands.append([paths.inswapper, reference_path, input_path, swapped])
        diffusion_input = swapped
    commands.append(
        _diffusion(
            request,
            paths,
            diffusion_input,
            mask_path,
            reference_path,
            output_path,
        )
    )
    return commands


def _diffusion(
    request: EditRequest,
    paths: EnginePaths,
    init_path: str,
    mask_path: str,
    reference_path: str,
    output_path: str,
) -> list[str]:
    model = paths.inpaint_model if request.operation in {"scene", "body"} else paths.model
    argv = [
        paths.sd_cli,
        "-m",
        model,
        "-p",
        compose_prompt(request),
        "-n",
        request.negative,
        "-i",
        init_path,
        "--strength",
        f"{request.strength:.2f}",
        "--cfg-scale",
        f"{request.cfg:.1f}",
        "--steps",
        str(request.steps),
        "--seed",
        str(request.seed),
        "-W",
        str(request.width),
        "-H",
        str(request.height),
        "--sampling-method",
        "dpm++2m",
        "--scheduler",
        "karras",
        "-o",
        output_path,
    ]
    if paths.vae:
        argv.extend(["--vae", paths.vae])
    if request.has_mask and request.operation in {"scene", "body"}:
        argv.extend(["--mask", mask_path])
    if request.control == "canny":
        argv.extend(["--control-net", paths.control_canny, "--control-strength", f"{request.control_strength:.2f}"])
    elif request.control == "depth":
        argv.extend(["--control-net", paths.control_depth, "--control-strength", f"{request.control_strength:.2f}"])
    if request.has_reference and paths.ip_adapter:
        argv.extend(
            [
                "--clip_vision",
                paths.clip_vision,
                "--ip-adapter",
                paths.ip_adapter,
                "--ip-adapter-image",
                reference_path,
                "--ip-adapter-strength",
                f"{request.face_strength:.2f}",
            ]
        )
    if request.lora_path:
        argv.extend(["--lora", f"{request.lora_path}:{request.lora_strength:.2f}"])
    return argv


def load_config(path: Path) -> dict[str, str]:
    """Read editor.config.json. A missing file uses the example keys only."""
    if not path.is_file():
        return {}
    loaded = json.loads(path.read_text(encoding="utf-8"))
    return {str(key): str(value) for key, value in loaded.items()}


def _clamp(value: float, low: float, high: float) -> float:
    return min(high, max(low, value))
