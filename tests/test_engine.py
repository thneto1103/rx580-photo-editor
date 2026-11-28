from editor.captions import caption_line, clean_note
from editor.engine import EnginePaths, build_commands, clamp_request, fit_size
import pytest


def test_fit_size_rounds_to_64() -> None:
    assert fit_size(768, 1024) == (384, 512)


def test_scene_command_inpaints_the_mask() -> None:
    request = _request("scene")
    commands = build_commands(request, EnginePaths.from_mapping({}), "in.png", "mask.png", "ref.png", "out.png")
    argv = commands[0]
    assert "realistic-vision-inpaint.safetensors" in " ".join(argv)
    assert argv[argv.index("--mask") + 1] == "mask.png"
    assert "--strength" in argv


def test_photo_command_uses_the_photoreal_checkpoint() -> None:
    request = _request("photo", strength=0.3, has_mask=False)
    argv = build_commands(request, EnginePaths.from_mapping({}), "in.png", "mask.png", "ref.png", "out.png")[0]
    assert "realistic-vision.safetensors" in " ".join(argv)
    assert "--mask" not in argv
    strength = argv[argv.index("--strength") + 1]
    assert strength == "0.30"


def test_restricted_face_calls_facefusion() -> None:
    request = _request("face", profile="restricted", has_reference=True, has_mask=False)
    argv = build_commands(request, EnginePaths.from_mapping({}), "in.png", "mask.png", "ref.png", "out.png")[0]
    assert "headless-run" in argv
    assert "facefusion.py" in argv
    assert "sd-cli" not in argv


def test_open_face_swaps_then_blends() -> None:
    paths = EnginePaths.from_mapping({"inswapper": "inswapper-run"})
    request = _request("face", has_reference=True, has_mask=False, strength=0.25)
    commands = build_commands(request, paths, "in.png", "mask.png", "ref.png", "out.png")
    assert commands[0][0] == "inswapper-run"
    assert commands[1][commands[1].index("--strength") + 1] == "0.25"


def test_lora_trigger_is_prefixed() -> None:
    request = _request("photo", lora_trigger="ohwx", lora_path="models/loras/ohwx.safetensors", has_mask=False)
    argv = build_commands(request, EnginePaths.from_mapping({}), "in.png", "mask.png", "ref.png", "out.png")[0]
    assert argv[argv.index("-p") + 1].startswith("ohwx, ")
    assert "--lora" in argv


def test_scene_without_a_mask_is_rejected() -> None:
    with pytest.raises(ValueError):
        from editor.engine import validate_files

        validate_files(_request("scene", has_mask=False))


def test_caption_drops_the_face() -> None:
    assert clean_note("blue eyes, white shirt, window light") == "white shirt, window light"
    assert caption_line("ohwx", "pretty face, sitting") == "ohwx, sitting"


def _request(operation: str, **overrides):
    payload = {
        "operation": operation,
        "profile": "open",
        "prompt": "a sunlit kitchen, photograph",
        "negative": "cartoon",
        "strength": 0.85,
        "cfg": 5,
        "steps": 28,
        "seed": 7,
        "control": "canny",
        "control_strength": 0.6,
        "face_strength": 0.6,
        "width": 800,
        "height": 1000,
        "has_mask": True,
        "has_reference": False,
    }
    payload.update(overrides)
    return clamp_request(payload)
