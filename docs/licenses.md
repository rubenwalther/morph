# Third-party licenses

[Back to the README](../README.md)

Morph itself is MIT licensed, see [LICENSE](../LICENSE). It uses these packages and models; they keep their own licenses. Check them before you redistribute a bundled build.

Licenses as published by each project at the time of writing; verify them for the versions you install.

| Package | Used for | License |
|---|---|---|
| anthropic | Claude API | MIT |
| numpy | audio and image arrays | BSD-3-Clause |
| pillow | screenshots | MIT-CMU (HPND) |
| mss | screenshots | MIT |
| keyring | keys in the Windows Credential Manager | MIT |
| sounddevice (with PortAudio) | microphone | MIT |
| faster-whisper (with CTranslate2, tokenizers, PyAV, onnxruntime) | speech recognition | MIT; dependencies MIT, Apache-2.0, BSD-3-Clause (PyAV wheels contain FFmpeg, LGPL) |
| huggingface_hub (dependency of faster-whisper) | downloads the Whisper model at first use | Apache-2.0 |
| Whisper models large-v3-turbo (GPU) and small (CPU), downloaded at first use | speech recognition | MIT |
| PySide6 / Qt | overlay, tray app | LGPL-3.0 (or commercial) |
| Qt WebEngine (Chromium, part of PySide6) | draws the overlay and the figure | LGPL-3.0 (Qt); Chromium: BSD-3-Clause and others |
| uiautomation | reading buttons on Windows | Apache-2.0 |
| comtypes | Windows COM | MIT |
| playwright (with Chromium) | swarm browser helpers | Apache-2.0 (Chromium: BSD-3-Clause and others) |
| piper-tts, optional (`--extra piper`) | local voice | from the piper1-gpl project, GPL-3.0 as published there; not installed by default |
| Piper voice de_DE-thorsten-high, optional | local voice | see its model card (Thorsten dataset) |
| google-genai, optional (`--extra gemini`) | swarm with Gemini | Apache-2.0 |
| nvidia-cublas-cu12, nvidia-cudnn-cu12, optional (`--extra gpu`) | speech recognition on the GPU | NVIDIA proprietary license |
| hatchling (build only) | packaging | MIT |

Not bundled, used if you install them: Claude Code (Anthropic terms), Ollama (MIT), Google Cloud Text-to-Speech (Google terms).
The default model for the local brain, `qwen2.5vl:3b` (pulled by you with Ollama), is not part of this project. The Qwen2.5-VL
models do not all have the same license: as far as known, the 7B model is Apache-2.0, while the 3B model has its own Qwen
license with restrictions (research or non-commercial). **Check the model's license before use**, and choose another model in
`[gehirn] lokal_modell` if it does not fit.
The figure (Morph, `dirigent/web/morph.js` and `dirigent/web/dirigent-blob.js`) is part of this project and under its MIT license.
Bundled font: Patrick Hand by Patrick Wagesreiter (`dirigent/web/PatrickHand-latin.woff2` and `-latin-ext.woff2`, unchanged from the npm package `@fontsource/patrick-hand`), SIL Open Font License 1.1, see [PatrickHand-OFL.txt](../dirigent/web/PatrickHand-OFL.txt).
Bundled font: Inter by The Inter Project Authors (`dirigent/web/Inter-Morph.woff2`, a subset of Inter 4.001 from the npm package `inter-ui`), SIL Open Font License 1.1, see [Inter-OFL.txt](../dirigent/web/Inter-OFL.txt).

## The figure

The figure Morph is the author's own work. Its earlier CSS version, called "r2" in the code, is Morph's own predecessor, not third-party material.
