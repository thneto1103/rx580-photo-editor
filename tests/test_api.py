import base64
import io
import json
import threading
import time
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen

from PIL import Image

from editor.server import Handler


def test_scene_job_finishes_in_preview() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        payload = {
            "operation": "scene",
            "profile": "open",
            "prompt": "a sunlit kitchen, photograph",
            "negative": "cartoon",
            "strength": 0.85,
            "cfg": 5,
            "steps": 20,
            "seed": 3,
            "control": "canny",
            "width": 640,
            "height": 832,
            "image": _png(),
            "mask": _png(),
        }
        created = _post(port, "/api/jobs", payload)
        assert created["ok"] is True
        job = _wait(port, created["job"]["id"])
        assert job["status"] == "done"
        assert job["mode"] == "preview"
        assert "--mask" in " ".join(job["commands"][0])
    finally:
        server.shutdown()


def test_minor_prompt_is_rejected_by_the_api() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        payload = {"operation": "photo", "prompt": "nude 15 year old", "image": _png()}
        body, code = _post_raw(port, "/api/jobs", payload)
        assert code == 400
        assert body["ok"] is False
    finally:
        server.shutdown()


def _png() -> str:
    image = Image.new("RGB", (64, 64), (180, 160, 140))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def _post(port: int, path: str, payload: dict) -> dict:
    body, code = _post_raw(port, path, payload)
    assert code == 202
    return body


def _post_raw(port: int, path: str, payload: dict) -> tuple[dict, int]:
    request = Request(
        f"http://127.0.0.1:{port}{path}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urlopen(request) as response:
            return json.loads(response.read().decode("utf-8")), response.status
    except Exception as error:
        if hasattr(error, "code") and hasattr(error, "read"):
            return json.loads(error.read().decode("utf-8")), error.code
        raise


def _wait(port: int, job_id: str) -> dict:
    for _ in range(50):
        with urlopen(f"http://127.0.0.1:{port}/api/jobs/{job_id}") as response:
            job = json.loads(response.read().decode("utf-8"))["job"]
        if job["status"] in {"done", "error"}:
            return job
        time.sleep(0.05)
    raise AssertionError("job did not finish")
