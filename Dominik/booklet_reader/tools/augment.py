"""Make many photo-like variants of each booklet image.

Simulates what a phone photo at the pharmacy counter looks like: tilted/rotated booklet,
uneven light, shadow of a hand, glare, blur, noise, low resolution, JPEG artefacts.

Text stays readable to a human at "mild"/"medium"; "hard" is meant to find where the
model breaks. The labels (ground_truth/entries.csv) are per row, not per pixel, so they
stay valid for every variant: variant -> source image is recorded in manifest.csv.

Usage (inside the container):
    python tools/augment.py --per-level 10
    python tools/augment.py --inputs /data/booklets /app/data/raw_extra --levels hard --per-level 30
"""
from __future__ import annotations

import argparse
import csv
import json
import zlib
from pathlib import Path

import cv2
import numpy as np

LEVELS = {
    #            rot°  persp  scale       bright       contrast     blur  noise  jpeg       down  shadow glare
    "mild":   dict(rot=3,  persp=0.02, scale=(0.95, 1.0), bright=(-15, 15), contr=(0.9, 1.1),  blur=0.3, noise=4,  jpeg=(80, 95), down=0.0, shadow=0.3, glare=0.1),
    "medium": dict(rot=7,  persp=0.05, scale=(0.85, 1.0), bright=(-35, 30), contr=(0.75, 1.2), blur=0.6, noise=8,  jpeg=(55, 85), down=0.4, shadow=0.6, glare=0.3),
    "hard":   dict(rot=12, persp=0.08, scale=(0.70, 0.95), bright=(-60, 45), contr=(0.6, 1.3), blur=0.9, noise=14, jpeg=(30, 60), down=0.8, shadow=0.8, glare=0.5),
}


def perspective(img, rng, cfg, p):
    h, w = img.shape[:2]
    d = cfg["persp"]
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    jitter = rng.uniform(-d, d, size=(4, 2)) * [w, h]
    dst = (src + jitter).astype(np.float32)
    M = cv2.getPerspectiveTransform(src, dst)
    # Rotation + scale around the centre, applied after the perspective warp.
    angle = rng.uniform(-cfg["rot"], cfg["rot"])
    scale = rng.uniform(*cfg["scale"])
    R = np.vstack([cv2.getRotationMatrix2D((w / 2, h / 2), angle, scale), [0, 0, 1]])
    # Plausible counter / table colours (BGR): wood, light grey, white, dark grey, beige.
    palette = [(60, 100, 150), (190, 190, 185), (235, 235, 235), (60, 60, 60), (170, 200, 215)]
    base = np.array(palette[int(rng.integers(len(palette)))]) + rng.integers(-15, 16, size=3)
    bg = tuple(int(x) for x in np.clip(base, 0, 255))
    out = cv2.warpPerspective(img, R @ M, (w, h), borderMode=cv2.BORDER_CONSTANT, borderValue=bg)
    p.update(rotation_deg=round(angle, 2), scale=round(scale, 3))
    return out


def lighting(img, rng, cfg, p):
    out = img.astype(np.float32)
    c = rng.uniform(*cfg["contr"])
    b = rng.uniform(*cfg["bright"])
    out = out * c + b
    # Colour temperature: warm (indoor bulb) or cool (daylight / screen).
    t = rng.uniform(-20, 20)
    out[..., 2] += t   # R (OpenCV is BGR)
    out[..., 0] -= t   # B
    p.update(contrast=round(c, 2), brightness=round(b, 1), temperature=round(t, 1))
    h, w = img.shape[:2]
    if rng.random() < cfg["shadow"]:
        # Soft linear shadow, e.g. from a hand or phone held over the booklet.
        ang = rng.uniform(0, 2 * np.pi)
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        g = (np.cos(ang) * (xx / w - 0.5) + np.sin(ang) * (yy / h - 0.5))
        g = (g - g.min()) / (np.ptp(g) + 1e-6)
        strength = rng.uniform(0.25, 0.6)
        out *= (1 - strength * g)[..., None]
        p["shadow"] = round(strength, 2)
    if rng.random() < cfg["glare"]:
        # Glossy-sticker / ceiling-light glare spot.
        cx, cy = rng.uniform(0.2, 0.8) * w, rng.uniform(0.2, 0.8) * h
        r = rng.uniform(0.08, 0.2) * w
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        spot = np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r * r)))
        amt = rng.uniform(60, 140)
        out += amt * spot[..., None]
        p["glare"] = round(amt, 1)
    return np.clip(out, 0, 255).astype(np.uint8)


def degrade(img, rng, cfg, p):
    out = img
    if rng.random() < cfg["blur"]:
        if rng.random() < 0.5:
            k = int(rng.choice([3, 5, 7] if cfg["rot"] > 3 else [3]))
            out = cv2.GaussianBlur(out, (k, k), 0)
            p["gauss_blur"] = k
        else:  # motion blur: shaky hand
            k = int(rng.choice([5, 7, 9] if cfg["rot"] > 3 else [3, 5]))
            kern = np.zeros((k, k), np.float32)
            kern[k // 2, :] = 1.0 / k
            M = cv2.getRotationMatrix2D((k / 2 - 0.5, k / 2 - 0.5), rng.uniform(0, 180), 1)
            kern = cv2.warpAffine(kern, M, (k, k))
            kern /= kern.sum() + 1e-6
            out = cv2.filter2D(out, -1, kern)
            p["motion_blur"] = k
    if rng.random() < cfg["down"]:
        h, w = out.shape[:2]
        f = rng.uniform(0.35, 0.7)
        out = cv2.resize(cv2.resize(out, (int(w * f), int(h * f)), interpolation=cv2.INTER_AREA), (w, h))
        p["downscale"] = round(f, 2)
    sigma = rng.uniform(0, cfg["noise"])
    out = np.clip(out.astype(np.float32) + rng.normal(0, sigma, out.shape), 0, 255).astype(np.uint8)
    p["noise_sigma"] = round(sigma, 1)
    return out


def make_variant(img, rng, cfg):
    p: dict = {}
    out = perspective(img, rng, cfg, p)
    out = lighting(out, rng, cfg, p)
    out = degrade(out, rng, cfg, p)
    q = int(rng.integers(*cfg["jpeg"]))
    p["jpeg_quality"] = q
    return out, p, q


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inputs", nargs="+", default=["/data/booklets", "/app/data/raw_extra"])
    ap.add_argument("--out", default="/app/data/augmented")
    ap.add_argument("--levels", nargs="+", default=list(LEVELS), choices=list(LEVELS))
    ap.add_argument("--per-level", type=int, default=10)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()

    out_dir = Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    images = sorted(
        f for d in a.inputs if Path(d).is_dir()
        for f in Path(d).iterdir() if f.suffix.lower() in {".jpg", ".jpeg", ".png"}
    )
    if not images:
        raise SystemExit(f"No images found in {a.inputs}")

    rows = []
    for src in images:
        img = cv2.imread(str(src))
        if img is None:
            print(f"skip unreadable {src}")
            continue
        for level in a.levels:
            for i in range(a.per_level):
                # Seed from file name + level + index: re-running gives identical variants.
                seed = zlib.crc32(f"{a.seed}|{src.name}|{level}|{i}".encode())
                rng = np.random.default_rng(seed)
                out, params, q = make_variant(img, rng, LEVELS[level])
                name = f"{src.stem}__{level}_{i:03d}.jpg"
                cv2.imwrite(str(out_dir / name), out, [cv2.IMWRITE_JPEG_QUALITY, q])
                rows.append(dict(variant=name, source=src.name, level=level, seed=seed, params=json.dumps(params)))
        print(f"{src.name}: {len(a.levels) * a.per_level} variants")

    with open(out_dir / "manifest.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["variant", "source", "level", "seed", "params"])
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} variants -> {out_dir} (manifest.csv maps each to its source image)")


if __name__ == "__main__":
    main()
