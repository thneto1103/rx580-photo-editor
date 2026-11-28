"""Local page and job API. Binds to 127.0.0.1 only."""

from __future__ import annotations

import base64
import io
import json
import mimetypes
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from PIL import Image, ImageDraw

from editor.captions import CaptionError, write_dataset
from editor.engine import EnginePaths, build_commands, clamp_request, load_config, resolve_lora, validate_files
from editor.gpu import detect_gpu, engine_available
from editor.preview import render_preview
from editor.safety import PromptRejected, check_prompt
from editor.store import JobStore

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
VAR = ROOT / "var"
OUTPUTS = VAR / "outputs"
UPLOADS = VAR / "uploads"
DATASET = VAR / "dataset"
CONFIG_PATH = ROOT / "editor.config.json"

STORE = JobStore()
CONFIG = load_config(CONFIG_PATH)
PATHS = EnginePaths.from_mapping(CONFIG)
LORA_DIR = ROOT / CONFIG.get("lora_dir", "models/loras")
Image.MAX_IMAGE_PIXELS = 16_000_000


class EditorBusy(Exception):
    """One diffusion job is already using the GPU."""


def main() -> None:
    host = CONFIG.get("listen", "127.0.0.1")
    port = int(CONFIG.get("port", "8765"))
    if host not in {"127.0.0.1", "localhost"}:
        raise SystemExit("Refusing to listen on a public address. Use 127.0.0.1.")
    OUTPUTS.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"Local editor at http://{host}:{port}", flush=True)
    server.serve_forever()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path in {"/", "/index.html"}:
            self._file(WEB / "index.html", WEB)
            return
        if path.startswith("/web/"):
            self._file(WEB / path.removeprefix("/web/"), WEB)
            return
        if path == "/api/status":
            self._json(status_payload())
            return
        if path == "/sample.png":
            self._file(ensure_sample(), VAR)
            return
        if path.startswith("/outputs/"):
            self._file(OUTPUTS / Path(path).name, OUTPUTS)
            return
        if path.startswith("/api/jobs/"):
            job = STORE.get(path.rsplit("/", 1)[-1])
            if job is None:
                self._json({"ok": False, "error": "No such job."}, 404)
                return
            self._json({"ok": True, "job": public_job(job)})
            return
        self._json({"ok": False, "error": "Not found."}, 404)

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        try:
            payload = json.loads(self._body().decode("utf-8"))
        except json.JSONDecodeError:
            self._json({"ok": False, "error": "Send a JSON body."}, 400)
            return
        except ValueError as error:
            self._json({"ok": False, "error": str(error)}, 400)
            return
        try:
            if path == "/api/jobs":
                job = enqueue(payload)
                self._json({"ok": True, "job": public_job(job)}, 202)
                return
            if path == "/api/dataset":
                folder = save_dataset(payload)
                self._json({"ok": True, "folder": str(folder)})
                return
        except EditorBusy as error:
            self._json({"ok": False, "error": str(error)}, 409)
            return
        except (PromptRejected, ValueError, CaptionError, OSError) as error:
            self._json({"ok": False, "error": str(error)}, 400)
            return
        self._json({"ok": False, "error": "Not found."}, 404)

    def log_message(self, fmt: str, *args) -> None:
        print(f"{self.address_string()} {fmt % args}")

    def _body(self) -> bytes:
        raw_length = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_length)
        except ValueError as error:
            raise ValueError("Bad content length.") from error
        if length < 0 or length > 25_000_000:
            raise ValueError("That picture is over 25 MB.")
        return self.rfile.read(length)

    def _json(self, payload: dict, code: int = 200) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _file(self, path: Path, root: Path) -> None:
        resolved = path.resolve()
        if not resolved.is_file() or not resolved.is_relative_to(root.resolve()):
            self._json({"ok": False, "error": "Not found."}, 404)
            return
        data = resolved.read_bytes()
        mime = mimetypes.guess_type(resolved.name)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def status_payload() -> dict:
    gpu = detect_gpu()
    ready = engine_available(PATHS.sd_cli)
    return {
        "ok": True,
        "mode": "vulkan" if ready else "preview",
        "gpu": gpu,
        "message": "sd-cli is on this PC." if ready else "Preview mode. sd-cli is not installed here yet.",
    }


def enqueue(payload: dict) -> dict:
    if STORE.busy():
        raise EditorBusy("An edit is already running.")
    lora_path = resolve_lora(str(payload.get("lora_path", "")), LORA_DIR)
    check_prompt(
        " ".join(
            [
                str(payload.get("lora_trigger", "")),
                str(payload.get("prompt", "")),
                str(payload.get("negative", "")),
            ]
        )
    )
    image = _decode(payload.get("image"))
    if image is None:
        raise ValueError("Open a photo first.")
    mask = _decode(payload.get("mask"))
    reference = _decode(payload.get("reference"))
    operation = str(payload.get("operation", "")).lower()
    profile = str(payload.get("profile", "open")).lower()
    job = STORE.create({"operation": operation, "profile": profile})
    job_id = job["id"]
    folder = UPLOADS / job_id
    folder.mkdir(parents=True, exist_ok=True)
    input_path = folder / "input.png"
    mask_path = folder / "mask.png"
    reference_path = folder / "reference.png"
    output_path = OUTPUTS / f"{job_id}.png"
    image.save(input_path, format="PNG")
    has_mask = _save(mask, mask_path)
    has_reference = _save(reference, reference_path)
    try:
        request = clamp_request(
            {
                **payload,
                "lora_path": lora_path,
                "width": image.size[0],
                "height": image.size[1],
                "has_mask": has_mask,
                "has_reference": has_reference,
            }
        )
        validate_files(request)
    except ValueError as error:
        STORE.update(job_id, status="error", error=str(error))
        raise
    commands = build_commands(
        request,
        PATHS,
        str(input_path),
        str(mask_path),
        str(reference_path),
        str(output_path),
        str(folder / "swapped.png"),
    )
    job = STORE.update(
        job_id,
        status="running",
        commands=commands,
        prompt=request.prompt,
        strength=request.strength,
        seed=request.seed,
    )
    threading.Thread(
        target=_run,
        args=(job_id, request.operation, input_path, mask_path, output_path, commands),
        daemon=True,
    ).start()
    return job


def save_dataset(payload: dict) -> Path:
    notes = payload.get("rows", [])
    trigger = str(payload.get("trigger", ""))
    blob = " ".join([trigger, *[str(row.get("note", "")) for row in notes]])
    check_prompt(blob)
    return write_dataset(DATASET, trigger, list(notes))


def _run(job_id: str, operation: str, source: Path, mask: Path, output: Path, commands: list[list[str]]) -> None:
    try:
        if engine_available(PATHS.sd_cli) and operation != "upscale":
            _run_commands(commands)
            mode = "vulkan"
        elif operation == "upscale" and engine_available(PATHS.upscayl):
            _run_commands(commands)
            mode = "vulkan"
        else:
            render_preview(operation, source, mask if mask.is_file() else None, output, f"preview {operation}")
            mode = "preview"
        STORE.update(job_id, status="done", mode=mode, result=f"/outputs/{job_id}.png")
    except Exception as error:
        STORE.update(job_id, status="error", error=str(error)[:500])


def _run_commands(commands: list[list[str]]) -> None:
    for argv in commands:
        completed = subprocess.run(argv, capture_output=True, text=True, timeout=3600, check=False)
        if completed.returncode != 0:
            tail = (completed.stderr or completed.stdout or "The edit failed.")[-500:]
            raise RuntimeError(tail)


def public_job(job: dict) -> dict:
    return {
        "id": job["id"],
        "status": job.get("status"),
        "operation": job.get("operation"),
        "profile": job.get("profile"),
        "mode": job.get("mode"),
        "result": job.get("result"),
        "error": job.get("error"),
        "commands": job.get("commands", []),
        "strength": job.get("strength"),
        "seed": job.get("seed"),
    }


def _decode(encoded: object) -> Image.Image | None:
    if not encoded:
        return None
    text = str(encoded)
    if "," in text:
        text = text.split(",", 1)[1]
    try:
        raw = base64.b64decode(text)
        with Image.open(io.BytesIO(raw)) as opened:
            image = opened.convert("RGB")
            image.load()
            image.thumbnail((1024, 1024))
            return image.copy()
    except Exception as error:
        raise ValueError("That file is not a usable photo.") from error


def _save(image: Image.Image | None, path: Path) -> bool:
    if image is None:
        return False
    image.save(path, format="PNG")
    return True


def ensure_sample() -> Path:
    path = VAR / "sample.png"
    if path.is_file():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (640, 832), (214, 196, 176))
    draw = ImageDraw.Draw(image)
    draw.ellipse((220, 90, 420, 310), fill=(186, 142, 120))
    draw.rounded_rectangle((180, 300, 460, 760), radius=40, fill=(92, 122, 112))
    draw.rectangle((0, 620, 640, 832), fill=(168, 154, 132))
    image.save(path, format="PNG")
    return path


if __name__ == "__main__":
    main()
