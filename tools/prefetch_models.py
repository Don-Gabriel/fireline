"""Pre-download small pretrained models and check each one runs on this laptop's 4 GB GPU.

Environment prep only (run before kickoff) - no project code. Every model here is a public
pretrained checkpoint and belongs in the "pretrained models used" disclosure if it ends up
in the submission.

    .venv\\Scripts\\python tools\\prefetch_models.py            # download + smoke test
    .venv\\Scripts\\python tools\\prefetch_models.py --offline  # prove it all loads with no internet
"""
from __future__ import annotations

import os
import sys
import time
import traceback
from pathlib import Path

OFFLINE = "--offline" in sys.argv
if OFFLINE:
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("YOLO_VERBOSE", "false")

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
WEIGHTS = ROOT / "models"
WEIGHTS.mkdir(exist_ok=True)
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
results: list[tuple[str, str, str]] = []


def vram_mb() -> float:
    return torch.cuda.max_memory_allocated() / 1e6 if DEVICE == "cuda" else 0.0


def step(name: str):
    def deco(fn):
        t = time.time()
        if DEVICE == "cuda":
            torch.cuda.empty_cache()
            torch.cuda.reset_peak_memory_stats()
        try:
            note = fn() or ""
            results.append((name, "OK", f"{time.time() - t:5.1f}s  peak VRAM {vram_mb():6.0f} MB  {note}"))
        except Exception as exc:  # keep going: one failed model must not block the rest
            results.append((name, "FAIL", f"{type(exc).__name__}: {str(exc)[:160]}"))
            traceback.print_exc()
        print(f"[{results[-1][1]:4}] {name}: {results[-1][2]}", flush=True)
        return fn
    return deco


# ---------------------------------------------------------------- detection / segmentation / classification
def _yolo(weights: str):
    from ultralytics import YOLO
    os.chdir(WEIGHTS)                      # ultralytics downloads into the working directory
    try:
        model = YOLO(weights)
        out = model.predict(np.zeros((640, 640, 3), dtype=np.uint8), device=0 if DEVICE == "cuda" else "cpu", verbose=False)
    finally:
        os.chdir(ROOT)
    return f"{weights} -> {len(out)} result"


for w in ("yolo11n.pt", "yolo11s.pt", "yolo11n-seg.pt", "yolo11n-cls.pt"):
    step(f"ultralytics {w}")(lambda w=w: _yolo(w))


# ---------------------------------------------------------------- image backbones (frozen features / fine-tune heads)
def _timm(name: str):
    import timm
    model = timm.create_model(name, pretrained=True, num_classes=0).eval().to(DEVICE)
    cfg = timm.data.resolve_model_data_config(model)
    x = torch.randn(4, *cfg["input_size"], device=DEVICE)
    with torch.no_grad(), torch.autocast(DEVICE, enabled=DEVICE == "cuda"):
        feat = model(x)
    return f"input {tuple(cfg['input_size'])} -> embedding {feat.shape[-1]}"


for n in ("efficientnet_b0.ra_in1k", "convnext_tiny.in12k_ft_in1k", "vit_small_patch14_dinov2.lvd142m"):
    step(f"timm {n}")(lambda n=n: _timm(n))


# ---------------------------------------------------------------- image-text models (zero-shot / open-set species)
def _open_clip(model_id: str, pretrained: str | None = None):
    import open_clip
    model, _, preprocess = open_clip.create_model_and_transforms(model_id, pretrained=pretrained)
    tok = open_clip.get_tokenizer(model_id)
    model = model.eval().to(DEVICE)
    img = torch.randn(4, 3, 224, 224, device=DEVICE)
    txt = tok(["a photo of an Indian elephant", "a photo of a Nilgiri tahr", "a photo of a gaur"]).to(DEVICE)
    with torch.no_grad(), torch.autocast(DEVICE, enabled=DEVICE == "cuda"):
        i, t = model.encode_image(img), model.encode_text(txt)
    return f"image emb {i.shape[-1]}, text emb {t.shape[-1]}"


step("open_clip BioCLIP (imageomics/bioclip)")(lambda: _open_clip("hf-hub:imageomics/bioclip"))
step("open_clip ViT-B-32 (laion2b_s34b_b79k)")(lambda: _open_clip("ViT-B-32", "laion2b_s34b_b79k"))


# ---------------------------------------------------------------- audio
@step("torchaudio mel-spectrogram on GPU")
def _mel():
    import torchaudio
    wav = torch.randn(1, 32000 * 5, device=DEVICE)
    mel = torchaudio.transforms.MelSpectrogram(sample_rate=32000, n_fft=1024, hop_length=320, n_mels=128).to(DEVICE)(wav)
    return f"torchaudio {torchaudio.__version__}, mel {tuple(mel.shape)}"


@step("librosa + soundfile round trip")
def _librosa():
    import librosa
    import soundfile as sf
    p = WEIGHTS / "_tone.wav"
    sf.write(p, 0.1 * np.sin(2 * np.pi * 440 * np.arange(22050) / 22050).astype(np.float32), 22050)
    y, sr = librosa.load(p, sr=None)
    m = librosa.feature.melspectrogram(y=y, sr=sr, n_mels=64)
    p.unlink()
    return f"librosa {librosa.__version__}, mel {m.shape}"


@step("transformers CLAP (laion/clap-htsat-unfused) zero-shot audio")
def _clap():
    from transformers import ClapModel, ClapProcessor
    name = "laion/clap-htsat-unfused"
    proc = ClapProcessor.from_pretrained(name)
    model = ClapModel.from_pretrained(name).eval().to(DEVICE)
    wave = np.random.randn(48000 * 5).astype(np.float32)
    try:
        inputs = proc(text=["bird song", "elephant rumble"], audio=wave, sampling_rate=48000, return_tensors="pt", padding=True)
    except TypeError:
        inputs = proc(text=["bird song", "elephant rumble"], audios=wave, sampling_rate=48000, return_tensors="pt", padding=True)
    inputs = {k: v.to(DEVICE) for k, v in inputs.items()}
    with torch.no_grad():
        out = model(**inputs)
    return f"logits {tuple(out.logits_per_audio.shape)}"


@step("transformers AST (MIT/ast-finetuned-audioset-10-10-0.4593)")
def _ast():
    from transformers import ASTFeatureExtractor, ASTForAudioClassification
    name = "MIT/ast-finetuned-audioset-10-10-0.4593"
    fe = ASTFeatureExtractor.from_pretrained(name)
    model = ASTForAudioClassification.from_pretrained(name).eval().to(DEVICE)
    inputs = fe(np.random.randn(16000 * 5).astype(np.float32), sampling_rate=16000, return_tensors="pt")
    with torch.no_grad():
        logits = model(**{k: v.to(DEVICE) for k, v in inputs.items()}).logits
    return f"{logits.shape[-1]} AudioSet classes"


# ---------------------------------------------------------------- summary
print("\n" + "=" * 100)
print(f"device={DEVICE}  torch={torch.__version__}  numpy={np.__version__}  offline={OFFLINE}")
ok = sum(r[1] == "OK" for r in results)
for name, status, note in results:
    print(f"{status:4}  {name:58} {note}")
print(f"{ok}/{len(results)} OK")
sys.exit(0 if ok == len(results) else 1)
