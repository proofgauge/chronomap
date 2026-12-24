"""Procedural paper, relief, and wash textures."""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageFilter


def _octave_noise(width: int, height: int, rng: np.random.Generator, cells: int) -> np.ndarray:
    grid_w = max(2, cells)
    grid_h = max(2, int(cells * height / max(width, 1)))
    coarse = rng.random((grid_h, grid_w), dtype=np.float32)
    img = Image.fromarray((coarse * 255).astype(np.uint8), mode="L")
    img = img.resize((width, height), resample=Image.Resampling.BICUBIC)
    return np.asarray(img, dtype=np.float32) / 255.0


def fractal_noise(width: int, height: int, seed: int = 7, octaves: int = 5) -> np.ndarray:
    rng = np.random.default_rng(seed)
    acc = np.zeros((height, width), dtype=np.float32)
    amp = 1.0
    total = 0.0
    cells = 4
    for _ in range(octaves):
        acc += amp * _octave_noise(width, height, rng, cells)
        total += amp
        amp *= 0.55
        cells *= 2
    acc /= max(total, 1e-6)
    acc -= acc.min()
    peak = float(acc.max())
    if peak > 0:
        acc /= peak
    return acc


def parchment_canvas(
    width: int,
    height: int,
    land_rgb: tuple[int, int, int],
    grain_amount: float = 1.0,
) -> Image.Image:
    noise = fractal_noise(width, height, seed=11, octaves=6)
    fibers = fractal_noise(width, height, seed=29, octaves=3)
    stain = fractal_noise(width, height, seed=47, octaves=4)
    base = np.zeros((height, width, 3), dtype=np.float32)
    base[..., 0] = land_rgb[0]
    base[..., 1] = land_rgb[1]
    base[..., 2] = land_rgb[2]
    grain = ((noise - 0.5) * 28.0 + (fibers - 0.5) * 10.0) * float(grain_amount)
    base += grain[..., None]
    # Warm tea stains toward the edges and random blooms.
    yy = np.linspace(-1.0, 1.0, height, dtype=np.float32)[:, None]
    xx = np.linspace(-1.0, 1.0, width, dtype=np.float32)[None, :]
    vignette = np.clip(xx * xx * 0.55 + yy * yy * 0.7, 0.0, 1.0)
    base[..., 0] -= vignette * 28.0 + stain * 10.0
    base[..., 1] -= vignette * 34.0 + stain * 14.0
    base[..., 2] -= vignette * 42.0 + stain * 18.0
    img = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), mode="RGB")
    return img.filter(ImageFilter.SMOOTH)


def dark_relief_canvas(width: int, height: int, grain_amount: float = 1.0) -> Image.Image:
    noise = fractal_noise(width, height, seed=3, octaves=5)
    amp = 10.0 * float(grain_amount)
    base = np.zeros((height, width, 3), dtype=np.float32)
    base[..., 0] = 8 + noise * amp
    base[..., 1] = 14 + noise * (amp + 2)
    base[..., 2] = 22 + noise * (amp + 6)
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), mode="RGB")


def nautical_wash(width: int, height: int, grain_amount: float = 1.0) -> Image.Image:
    noise = fractal_noise(width, height, seed=19, octaves=4)
    amp = 8.0 * float(grain_amount)
    base = np.zeros((height, width, 3), dtype=np.float32)
    base[..., 0] = 214 + noise * (amp + 2)
    base[..., 1] = 226 + noise * amp
    base[..., 2] = 230 + noise * max(amp - 2, 0)
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), mode="RGB")


def apply_land_relief(land_rgb: np.ndarray, seed: int = 5) -> np.ndarray:
    height, width = land_rgb.shape[:2]
    noise = fractal_noise(width, height, seed=seed, octaves=5)
    shade = (noise - 0.5) * 36.0
    out = land_rgb.astype(np.float32)
    out += shade[..., None]
    return np.clip(out, 0, 255).astype(np.uint8)
