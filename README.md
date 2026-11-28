# Local editor

A photo editor that runs on one PC: an AMD RX 580 with 8 GB and 32 GB of system RAM. The page stays on `127.0.0.1`. The picture is not uploaded anywhere.

`sd-cli` (stable-diffusion.cpp, built with Vulkan) does the pixels. This repo is the screen: mask, scene, body, face, a photographic pass, and a 2× upscale. If `sd-cli` is not installed yet, Run still finishes in **preview** so the controls can be learned. Preview tints the mask. It is not the model.

## Tutorial

1. Start the page: `python -m editor`, then open `http://127.0.0.1:8765`. The tutorial opens once. You can open it again from the top button.
2. **Open photo** or **Load sample**. Paint the area that a scene or body edit is allowed to change. Brush adds paint, eraser removes it.
3. **Scene** replaces that painted area (a room, a street). Strength starts at **0.85**. Canny holds the outline.
4. **Body** changes the painted region and holds the pose with depth. Strength starts at **0.70**.
5. **Face** needs **Face reference**, a second photo of the face to copy.
   - **Open** runs a local swap (when you set `inswapper` in `editor.config.json`), then blends at strength **0.25** so the face takes the photo’s light. Near **0.50** the face is invented again.
   - **Restricted** sends the same two photos to FaceFusion. If FaceFusion refuses, the job stops. This app does not remove that filter.
6. **Photographic** runs the whole frame through Realistic Vision at strength **0.30** and CFG **5**. Use it on an AI still after the edit looks right.
7. **Upscale** doubles the size. It does not repair a face. Run it last.
8. Drag **Compare** to see the original under the result. The line under Run is the exact program that was asked for.

One job at a time. A real 512 edit on the RX 580 is on the order of one to two minutes. The card must be the 8 GB model. A 4 GB card is a different machine: stay at 512 and skip anything larger.

## Person LoRA

You do not need a dataset for scene, body, face-from-a-reference, or the photographic pass.

Collect one only when a specific adult should appear without a reference photo on every job.

- 15–20 photos, one person, face visible, different angles and clothes.
- In **Caption a person set**, the trigger is a rare word such as `ohwx`. Each note is clothes, place, light, and pose. Words about the face are removed when the files are written.
- Train that folder on the same SD 1.5 base (Draw Things on the Mac is the trainer). Copy `ohwx.safetensors` into `models/loras/` and type the file name and the trigger here. Strength **0.80**.

## Install on the RX 580 PC

```bash
python -m pip install -r requirements.txt
python -m editor
```

Copy `editor.config.example.json` to `editor.config.json` and point `sd_cli` at the Vulkan build. Build it with `-DGGML_VULKAN=ON`. Put these files in `models/`:

| File | Role |
|---|---|
| `realistic-vision.safetensors` | Photographic pass and face blend |
| `realistic-vision-inpaint.safetensors` | Scene and body |
| `vae-ft-mse-840000.safetensors` | Color |
| `ip-adapter-plus_sd15.safetensors` and `clip-vision-h.safetensors` | Face reference during a diffusion pass |
| `control_canny_sd15.safetensors` and `control_depth_sd15.safetensors` | Outline and pose |

Optional, still local: FaceFusion for the restricted profile, an inswapper command for the open profile, and Upscayl on the PATH for a real 2× (`upscayl` is AGPL, so this repo calls the installed program and does not copy its source). InsightFace weights are non-commercial. Read that license before you download them.

The first real run should print a Vulkan device line that names the RX 580. If the name is missing, the page is still in preview.

## Tests

```bash
python -m pytest
```

The pytest suite never starts a GPU. It checks the commands, the minor-content refusal, and a preview job. The Playwright file in `tests/e2e` drives the page the same way: load the sample, paint, run a scene, and wait for a result. Install Playwright only on a machine where you want that browser run.
