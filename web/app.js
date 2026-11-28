const NEGATIVE = "cartoon, illustration, painting, cgi, 3d render, plastic skin, doll, airbrushed, extra person, duplicate, two people, deformed, extra limbs";

const PRESETS = {
  scene: { strength: 0.85, control: "canny", controlStrength: 0.6 },
  body: { strength: 0.7, control: "depth", controlStrength: 0.8 },
  face: { strength: 0.25, control: "off", controlStrength: 0.8 },
  photo: { strength: 0.3, control: "off", controlStrength: 0, cfg: 5 },
  upscale: { strength: 0.3, control: "off", controlStrength: 0 },
};

const TOUR = [
  { title: "The picture never leaves this PC", body: "This page calls a local program, sd-cli, on the RX 580. There is no account and no API key. If that program is missing, Run still finishes in preview so you can learn the controls.", target: "#status" },
  { title: "Open the photo", body: "Open photo loads the still you want to change. Load sample drops in a stand-in figure so you can try the mask before you have a file.", target: "[data-tour='open']" },
  { title: "Paint only what may change", body: "Brush paints the area. Eraser removes it. Scene and body edits are allowed to touch the paint and nothing else. Grow and shrink loosen or tighten the edge. The face and photographic passes use the whole frame.", target: "[data-tour='tools']" },
  { title: "Pick one job", body: "Scene replaces a room. Body changes the painted region and holds the pose with depth. Face needs a reference photo. Photographic is the pass that adds skin and lens texture to an AI still, at strength 0.30. Upscale doubles the size after that, and does not repair a bad face.", target: "[data-tour='ops']" },
  { title: "Say what should appear", body: "Write the scene in ordinary words. Strength is how far the model may move from the photo. For a face match, leave it near 0.25. Near 0.50 the face is invented again.", target: "[data-tour='prompt']" },
  { title: "Face reference and the two profiles", body: "Face reference is the photo of the face to copy. Open runs a local swap, then a light blend. Restricted sends the same pair to FaceFusion and stops if FaceFusion refuses. This page does not turn that filter off.", target: "[data-tour='reference']" },
  { title: "A person LoRA is optional", body: "Drop a .safetensors file trained on this same SD 1.5 base into models/loras. The trigger word is placed at the front of the prompt. You only need a caption folder when you want that face without a reference photo every time.", target: "[data-tour='lora']" },
  { title: "Run, then compare", body: "Run edit keeps one job at a time. Drag Compare to see the original under the result. The line under the button is the exact program the page asked the PC to run.", target: "[data-tour='run']" },
];

const state = {
  operation: "scene",
  profile: "open",
  tool: "brush",
  image: null,
  reference: null,
  undo: [],
  busy: false,
  tour: 0,
};

const mask = document.querySelector("#mask");
const maskCtx = mask.getContext("2d");
const base = document.querySelector("#base");
const result = document.querySelector("#result");
let drawing = false;
let last = null;

document.querySelector("#negative").value = NEGATIVE;
bindRanges();
bindTools();
bindOps();
bindFiles();
bindTutorial();
addRow();
refreshSummary();
loadStatus();

function bindRanges() {
  for (const [id, out] of [["brush", "brush-out"], ["strength", "strength-out"], ["cfg", "cfg-out"], ["steps", "steps-out"], ["control-strength", "control-out"], ["face-strength", "face-out"], ["lora-strength", "lora-out"]]) {
    const input = document.querySelector(`#${id}`);
    const target = document.querySelector(`#${out}`);
    const paint = () => {
      target.textContent = id === "brush" || id === "steps" ? input.value : Number(input.value).toFixed(2);
      refreshSummary();
    };
    input.addEventListener("input", paint);
    paint();
  }
  document.querySelector("#compare").addEventListener("input", (event) => {
    result.style.clipPath = `inset(0 ${100 - Number(event.target.value)}% 0 0)`;
  });
}

function bindTools() {
  document.querySelector("#tool-brush").onclick = () => setTool("brush");
  document.querySelector("#tool-erase").onclick = () => setTool("erase");
  document.querySelector("#mask-clear").onclick = () => { pushUndo(); maskCtx.clearRect(0, 0, mask.width, mask.height); };
  document.querySelector("#mask-invert").onclick = invertMask;
  document.querySelector("#mask-grow").onclick = () => dilate(1);
  document.querySelector("#mask-shrink").onclick = () => dilate(-1);
  document.querySelector("#undo").onclick = popUndo;
  mask.addEventListener("pointerdown", startDraw);
  mask.addEventListener("pointermove", moveDraw);
  window.addEventListener("pointerup", () => { drawing = false; last = null; });
  window.addEventListener("keydown", (event) => {
    if (event.target.matches("input, textarea")) return;
    if (event.key === "b") setTool("brush");
    if (event.key === "e") setTool("erase");
    if (event.key === "z" && event.ctrlKey) popUndo();
    if (event.key === "Enter" && event.ctrlKey) runJob();
  });
}

function bindOps() {
  for (const button of document.querySelectorAll(".op")) {
    button.onclick = () => {
      state.operation = button.dataset.op;
      for (const other of document.querySelectorAll(".op")) {
        const on = other === button;
        other.classList.toggle("is-on", on);
        other.setAttribute("aria-checked", on ? "true" : "false");
      }
      const preset = PRESETS[state.operation];
      document.querySelector("#strength").value = preset.strength;
      document.querySelector("#control").value = preset.control;
      document.querySelector("#control-strength").value = preset.controlStrength;
      document.querySelector("#strength").dispatchEvent(new Event("input"));
      document.querySelector("#control-strength").dispatchEvent(new Event("input"));
      refreshSummary();
    };
  }
  document.querySelector("#profile").onclick = () => {
    state.profile = state.profile === "open" ? "restricted" : "open";
    const button = document.querySelector("#profile");
    button.textContent = `Profile: ${state.profile}`;
    button.setAttribute("aria-pressed", state.profile === "restricted" ? "true" : "false");
    refreshSummary();
  };
  document.querySelector("#run").onclick = runJob;
  document.querySelector("#add-row").onclick = addRow;
  document.querySelector("#save-set").onclick = saveSet;
  for (const id of ["prompt", "seed", "lora-trigger", "lora-path"]) {
    document.querySelector(`#${id}`).addEventListener("input", refreshSummary);
  }
}

function bindFiles() {
  const photo = document.querySelector("#photo-file");
  const reference = document.querySelector("#reference-file");
  document.querySelector("#open-photo").onclick = () => photo.click();
  document.querySelector("#open-reference").onclick = () => reference.click();
  document.querySelector("#load-sample").onclick = () => loadUrl("/sample.png", "sample.png");
  photo.onchange = () => readFile(photo.files[0], false);
  reference.onchange = () => readFile(reference.files[0], true);
}

function bindTutorial() {
  const root = document.querySelector("#tutorial");
  document.querySelector("#open-tutorial").onclick = () => openTour(0);
  document.querySelector("#tour-next").onclick = () => {
    if (state.tour >= TOUR.length - 1) closeTour();
    else openTour(state.tour + 1);
  };
  document.querySelector("#tour-back").onclick = () => openTour(Math.max(0, state.tour - 1));
  root.addEventListener("click", (event) => {
    if (event.target === root) closeTour();
  });
  if (!localStorage.getItem("editor-tour")) openTour(0);
}

function openTour(index) {
  state.tour = index;
  const step = TOUR[index];
  document.querySelector("#tutorial").hidden = false;
  document.querySelector("#tour-step").textContent = `Step ${index + 1} of ${TOUR.length}`;
  document.querySelector("#tour-title").textContent = step.title;
  document.querySelector("#tour-body").textContent = step.body;
  document.querySelector("#tour-next").textContent = index === TOUR.length - 1 ? "Done" : "Next";
  document.querySelectorAll(".tour-target").forEach((node) => node.classList.remove("tour-target"));
  const target = document.querySelector(step.target);
  if (target) target.classList.add("tour-target");
}

function closeTour() {
  document.querySelector("#tutorial").hidden = true;
  document.querySelectorAll(".tour-target").forEach((node) => node.classList.remove("tour-target"));
  localStorage.setItem("editor-tour", "1");
}

async function loadStatus() {
  const response = await fetch("/api/status");
  const body = await response.json();
  const gpu = body.gpu && body.gpu.name ? body.gpu.name : "GPU name unavailable";
  document.querySelector("#status").textContent = `${body.mode === "vulkan" ? "Vulkan ready" : "Preview mode"}. ${gpu}. ${body.message}`;
}

function readFile(file, asReference) {
  if (!file) return;
  const url = URL.createObjectURL(file);
  loadUrl(url, file.name, asReference);
}

function loadUrl(url, name, asReference = false) {
  const image = new Image();
  image.onload = () => {
    if (asReference) {
      state.reference = image;
      document.querySelector("#file-name").textContent = `${document.querySelector("#file-name").textContent} · reference ready`;
      return;
    }
    state.image = image;
    base.src = url;
    base.hidden = false;
    document.querySelector("#empty").hidden = true;
    document.querySelector("#file-name").textContent = name;
    mask.width = image.naturalWidth;
    mask.height = image.naturalHeight;
    maskCtx.clearRect(0, 0, mask.width, mask.height);
    result.removeAttribute("src");
    state.undo = [];
    refreshSummary();
  };
  image.src = url;
}

function setTool(tool) {
  state.tool = tool;
  document.querySelector("#tool-brush").classList.toggle("is-on", tool === "brush");
  document.querySelector("#tool-erase").classList.toggle("is-on", tool === "erase");
  document.querySelector("#tool-brush").setAttribute("aria-pressed", tool === "brush" ? "true" : "false");
  document.querySelector("#tool-erase").setAttribute("aria-pressed", tool === "erase" ? "true" : "false");
}

function startDraw(event) {
  if (!state.image) return;
  drawing = true;
  pushUndo();
  last = point(event);
  stroke(last, last);
}

function moveDraw(event) {
  if (!drawing) return;
  const next = point(event);
  stroke(last, next);
  last = next;
}

function point(event) {
  const rect = mask.getBoundingClientRect();
  return {
    x: ((event.clientX - rect.left) / rect.width) * mask.width,
    y: ((event.clientY - rect.top) / rect.height) * mask.height,
  };
}

function stroke(from, to) {
  maskCtx.save();
  maskCtx.lineCap = "round";
  maskCtx.lineJoin = "round";
  maskCtx.lineWidth = Number(document.querySelector("#brush").value);
  if (state.tool === "erase") {
    maskCtx.globalCompositeOperation = "destination-out";
    maskCtx.strokeStyle = "rgba(0,0,0,1)";
  } else {
    maskCtx.globalCompositeOperation = "source-over";
    maskCtx.strokeStyle = "rgba(224, 90, 70, 0.55)";
  }
  maskCtx.beginPath();
  maskCtx.moveTo(from.x, from.y);
  maskCtx.lineTo(to.x, to.y);
  maskCtx.stroke();
  maskCtx.restore();
}

function pushUndo() {
  if (!mask.width) return;
  state.undo.push(maskCtx.getImageData(0, 0, mask.width, mask.height));
  if (state.undo.length > 15) state.undo.shift();
}

function popUndo() {
  const frame = state.undo.pop();
  if (!frame) return;
  maskCtx.putImageData(frame, 0, 0);
}

function invertMask() {
  if (!mask.width) return;
  pushUndo();
  const frame = maskCtx.getImageData(0, 0, mask.width, mask.height);
  for (let i = 0; i < frame.data.length; i += 4) {
    const on = frame.data[i + 3] > 16;
    frame.data[i] = 224;
    frame.data[i + 1] = 90;
    frame.data[i + 2] = 70;
    frame.data[i + 3] = on ? 0 : 140;
  }
  maskCtx.putImageData(frame, 0, 0);
}

function dilate(direction) {
  if (!mask.width) return;
  pushUndo();
  const frame = maskCtx.getImageData(0, 0, mask.width, mask.height);
  const copy = new Uint8ClampedArray(frame.data);
  const w = mask.width;
  const h = mask.height;
  const radius = 3;
  for (let y = 0; y < h; y += 2) {
    for (let x = 0; x < w; x += 2) {
      let hit = false;
      for (let dy = -radius; dy <= radius && !hit; dy += 1) {
        for (let dx = -radius; dx <= radius; dx += 1) {
          const xx = Math.min(w - 1, Math.max(0, x + dx));
          const yy = Math.min(h - 1, Math.max(0, y + dy));
          if (copy[(yy * w + xx) * 4 + 3] > 16) hit = true;
        }
      }
      const on = direction > 0 ? hit : copy[(y * w + x) * 4 + 3] > 16 && hit;
      const erase = direction < 0 && !neighborsClear(copy, w, h, x, y, radius);
      for (let dy = 0; dy < 2; dy += 1) {
        for (let dx = 0; dx < 2; dx += 1) {
          const xx = Math.min(w - 1, x + dx);
          const yy = Math.min(h - 1, y + dy);
          const index = (yy * w + xx) * 4;
          if (direction > 0 && hit) paintPixel(frame, index);
          if (direction < 0 && erase) frame.data[index + 3] = 0;
        }
      }
    }
  }
  maskCtx.putImageData(frame, 0, 0);
}

function neighborsClear(copy, w, h, x, y, radius) {
  for (let dy = -radius; dy <= radius; dy += 1) {
    for (let dx = -radius; dx <= radius; dx += 1) {
      const xx = Math.min(w - 1, Math.max(0, x + dx));
      const yy = Math.min(h - 1, Math.max(0, y + dy));
      if (copy[(yy * w + xx) * 4 + 3] <= 16) return true;
    }
  }
  return false;
}

function paintPixel(frame, index) {
  frame.data[index] = 224;
  frame.data[index + 1] = 90;
  frame.data[index + 2] = 70;
  frame.data[index + 3] = 140;
}

function maskHasPaint() {
  if (!mask.width) return false;
  const frame = maskCtx.getImageData(0, 0, mask.width, mask.height);
  for (let i = 3; i < frame.data.length; i += 16) {
    if (frame.data[i] > 16) return true;
  }
  return false;
}

function exportMask() {
  const visible = maskCtx.getImageData(0, 0, mask.width, mask.height);
  const copy = document.createElement("canvas");
  copy.width = mask.width;
  copy.height = mask.height;
  const ctx = copy.getContext("2d");
  const out = ctx.createImageData(mask.width, mask.height);
  for (let i = 0; i < visible.data.length; i += 4) {
    const on = visible.data[i + 3] > 16 ? 255 : 0;
    out.data[i] = on;
    out.data[i + 1] = on;
    out.data[i + 2] = on;
    out.data[i + 3] = 255;
  }
  ctx.putImageData(out, 0, 0);
  return copy.toDataURL("image/png");
}

function refreshSummary() {
  const strength = Number(document.querySelector("#strength").value).toFixed(2);
  const control = document.querySelector("#control").value;
  document.querySelector("#summary").textContent = `${state.operation} · strength ${strength} · ${control} · ${state.profile} profile · 512 on the long side`;
}

async function runJob() {
  if (state.busy) return;
  const error = document.querySelector("#job-error");
  error.hidden = true;
  if (!state.image) {
    showError("Open a photo first.");
    return;
  }
  state.busy = true;
  document.querySelector("#run").textContent = "Working…";
  const payload = {
    operation: state.operation,
    profile: state.profile,
    prompt: document.querySelector("#prompt").value,
    negative: document.querySelector("#negative").value,
    strength: Number(document.querySelector("#strength").value),
    cfg: Number(document.querySelector("#cfg").value),
    steps: Number(document.querySelector("#steps").value),
    seed: Number(document.querySelector("#seed").value),
    control: document.querySelector("#control").value,
    control_strength: Number(document.querySelector("#control-strength").value),
    face_strength: Number(document.querySelector("#face-strength").value),
    lora_path: loraPath(),
    lora_trigger: document.querySelector("#lora-trigger").value.trim(),
    lora_strength: Number(document.querySelector("#lora-strength").value),
    width: state.image.naturalWidth,
    height: state.image.naturalHeight,
    has_mask: maskHasPaint(),
    has_reference: Boolean(state.reference),
    image: base.src.startsWith("data:") ? base.src : await urlToData(base.src),
    mask: maskHasPaint() ? exportMask() : "",
    reference: state.reference ? await urlToData(state.reference.src) : "",
  };
  try {
    const created = await postJson("/api/jobs", payload);
    const finished = await poll(created.job.id);
    if (finished.status === "error") {
      showError(finished.error || "The edit failed.");
    } else if (finished.result) {
      result.src = `${finished.result}?t=${Date.now()}`;
      result.style.clipPath = "inset(0 0 0 0)";
      document.querySelector("#compare").value = "100";
      addHistory(finished);
    }
    showCommand(finished.commands || []);
  } catch (err) {
    showError(err.message);
  } finally {
    state.busy = false;
    document.querySelector("#run").textContent = "Run edit";
  }
}

function loraPath() {
  const name = document.querySelector("#lora-path").value.trim();
  if (!name) return "";
  return name.includes("/") || name.includes("\\") ? name : `models/loras/${name}`;
}

async function poll(id) {
  for (let attempt = 0; attempt < 600; attempt += 1) {
    const response = await fetch(`/api/jobs/${id}`);
    const body = await response.json();
    if (body.job.status === "done" || body.job.status === "error") return body.job;
    await new Promise((resolve) => setTimeout(resolve, 400));
  }
  throw new Error("The job did not finish.");
}

function showError(message) {
  const node = document.querySelector("#job-error");
  node.hidden = false;
  node.textContent = message;
}

function showCommand(commands) {
  const node = document.querySelector("#command");
  if (!commands.length) {
    node.hidden = true;
    return;
  }
  node.hidden = false;
  node.textContent = commands.map((argv) => argv.join(" ")).join("\n");
}

function addHistory(job) {
  const image = document.createElement("img");
  image.className = "shot";
  image.src = job.result;
  image.alt = job.operation;
  image.title = `${job.operation} · ${job.mode || "preview"}`;
  document.querySelector("#history").prepend(image);
}

function addRow() {
  const row = document.createElement("label");
  row.className = "field";
  row.innerHTML = "Photo note<input type=\"text\" class=\"note\" placeholder=\"white shirt, window light, sitting\">";
  document.querySelector("#rows").append(row);
}

async function saveSet() {
  const rows = [...document.querySelectorAll(".note")].map((input) => ({ note: input.value, source: "" }));
  try {
    const body = await postJson("/api/dataset", { trigger: document.querySelector("#trigger").value.trim(), rows });
    document.querySelector("#set-result").textContent = `Captions written to ${body.folder}`;
  } catch (err) {
    document.querySelector("#set-result").textContent = err.message;
  }
}

async function postJson(url, payload) {
  const response = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
  const body = await response.json();
  if (!response.ok || body.ok === false) throw new Error(body.error || "The request failed.");
  return body;
}

async function urlToData(url) {
  const response = await fetch(url);
  const blob = await response.blob();
  return await new Promise((resolve) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.readAsDataURL(blob);
  });
}
