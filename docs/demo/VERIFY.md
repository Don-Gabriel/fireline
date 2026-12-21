# Production and checks

Run from the repository root with the desk dependencies, Playwright for Python, desktop Chrome and FFmpeg on PATH. The capture script uses an isolated local database and headless browser with network services disabled. It writes images under `outputs/demo/`. No desktop capture is used.

```sh
python scripts/demo_capture.py
python scripts/render_demo.py --proof
python scripts/render_demo.py --software
ffprobe -v error -show_streams outputs/Fireline-4K.mp4
ffmpeg -v error -i outputs/Fireline-4K.mp4 -f null -
```

Omit `--software` to encode with NVIDIA NVENC, as in the [published cut](Fireline-4K.mp4). The renderer composes a native UHD canvas with native desktop captures, high-density phone views and programmatic titles and charts. The phone layouts use a 390 CSS pixel viewport. The footage is a scripted exercise. These checks do not establish use on physical phones.

The capture exercised two orders, four exports, both languages, closure and 97 comparison states including the initial state. The encoded file decoded through the end. We sampled the timeline for caption placement, screen changes, bilingual phone views, fire movement and final chart values. FFprobe reported H.264 at 3840 × 2160, 24 frames per second, 3,024 frames, and 48 kHz AAC audio. Both streams last 126 seconds.

## 22 December refresh

The closing comparison now includes work performed before a crew withdrew. It reports 6.4 versus 21.9 actions across 400 matched fires. We reused the original captures, rendered the revised comparison on the native UHD canvas and rechecked the full decode, frame count, audio and closing chart at 107 seconds. The desk footage follows the original exercise.
