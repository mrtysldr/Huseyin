import os
import cv2
import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.abspath(__file__))
REFS = os.path.join(os.path.dirname(ROOT), "referanslar")
ASSETS = os.path.join(ROOT, "assets")
SPR = os.path.join(ASSETS, "sprites")
os.makedirs(SPR, exist_ok=True)


def remove_bg_floodfill(rgb_img, tol=22, soft=12):
    h, w = rgb_img.shape[:2]
    # Estimate local border background (median of left+right+top border pixels)
    border = np.vstack([
        rgb_img[0:4, :].reshape(-1, 3),
        rgb_img[:, 0:4].reshape(-1, 3),
        rgb_img[:, w-4:w].reshape(-1, 3),
    ])
    bg = np.median(border, axis=0)
    dist = np.linalg.norm(rgb_img.astype(np.float32) - bg.astype(np.float32), axis=2)

    bg_cand = (dist < tol).astype(np.uint8)
    num_labels, labels = cv2.connectedComponents(bg_cand, connectivity=4)
    edge_labels = set()
    edge_labels.update(labels[0, :].tolist())
    edge_labels.update(labels[-1, :].tolist())
    edge_labels.update(labels[:, 0].tolist())
    edge_labels.update(labels[:, -1].tolist())
    edge_labels.discard(0)

    is_bg = np.isin(labels, list(edge_labels))
    alpha = np.where(is_bg, 0.0, 255.0).astype(np.float32)

    dil = cv2.dilate(is_bg.astype(np.uint8), np.ones((3, 3), np.uint8), iterations=1)
    edge_band = (dil > 0) & (~is_bg)
    edge_alpha = np.clip((dist - tol) / soft, 0.0, 1.0) * 255.0
    alpha[edge_band] = np.minimum(alpha[edge_band], edge_alpha[edge_band])

    # Suppress light grey floor shadow under feet (only bottom 10% of figure)
    hsv = cv2.cvtColor(rgb_img, cv2.COLOR_RGB2HSV)
    low_sat = hsv[:, :, 1] < 36
    shadow_cand = ((dist < tol + 34) & low_sat).astype(np.uint8)
    n2, l2 = cv2.connectedComponents(shadow_cand, connectivity=4)
    bg_l2 = set(l2[is_bg].tolist()) - {0}
    is_shadow = np.isin(l2, list(bg_l2)) & (~is_bg)
    bottom_zone = np.zeros_like(is_shadow)
    bottom_zone[int(h * 0.89):, :] = True
    alpha[is_shadow & bottom_zone] = 0.0

    # Keep ONLY largest foreground connected component
    fg = (alpha > 20).astype(np.uint8)
    nf, lf, stats, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
    if nf > 2:
        areas = stats[1:, cv2.CC_STAT_AREA]
        best = 1 + int(np.argmax(areas))
        keep = (lf == best)
        for lbl in range(1, nf):
            if stats[lbl, cv2.CC_STAT_AREA] > 0.25 * areas.max():
                keep |= (lf == lbl)
        alpha[~keep] = 0.0

    return np.dstack([rgb_img, np.clip(alpha, 0, 255).astype(np.uint8)])


def crop_tight(rgba, pad=6):
    ys, xs = np.where(rgba[:, :, 3] > 15)
    if len(ys) == 0:
        return rgba
    y0, y1 = max(0, ys.min() - pad), min(rgba.shape[0], ys.max() + pad + 1)
    x0, x1 = max(0, xs.min() - pad), min(rgba.shape[1], xs.max() + pad + 1)
    return rgba[y0:y1, x0:x1]


def split_sheet_valleys(img_path, y_range, x_cuts, tags, name_prefix, tol=24):
    im = np.array(Image.open(img_path).convert("RGB"))
    h, w = im.shape[:2]
    y0, y1 = int(h * y_range[0]), int(h * y_range[1])
    band = im[y0:y1, :]
    for (xf0, xf1), tag in zip(x_cuts, tags):
        x0, x1 = int(w * xf0), int(w * xf1)
        sub = band[:, x0:x1]
        rgba = crop_tight(remove_bg_floodfill(sub, tol=tol, soft=14))
        p = os.path.join(SPR, f"{name_prefix}_{tag}.png")
        Image.fromarray(rgba, "RGBA").save(p)
        print("Saved", p, rgba.shape)


for fn in os.listdir(SPR):
    os.remove(os.path.join(SPR, fn))

for fname, outname, tol in [
    ("pose_huseyin_kis.jpg", "huseyin_kis.png", 18),
    ("pose_kerim_kis.jpg", "kerim_kis.png", 18),
    ("prop_kizak.jpg", "kizak.png", 18),
]:
    im = np.array(Image.open(os.path.join(ASSETS, fname)).convert("RGB"))
    rgba = crop_tight(remove_bg_floodfill(im, tol=tol, soft=14))
    Image.fromarray(rgba, "RGBA").save(os.path.join(SPR, outname))

split_sheet_valleys(
    os.path.join(REFS, "karakter_huseyin.jpg"),
    (0.21, 0.91),
    [(0.02, 0.36), (0.37, 0.67), (0.68, 0.98)],
    ["front", "threeq", "side"],
    "huseyin_ev",
    tol=24,
)
split_sheet_valleys(
    os.path.join(REFS, "karakter_kerim.jpg"),
    (0.25, 0.80),
    [(0.02, 0.29), (0.29, 0.51), (0.51, 0.72), (0.72, 0.98)],
    ["front", "happy", "side", "back"],
    "kerim_ev",
    tol=24,
)
split_sheet_valleys(
    os.path.join(REFS, "karakter_masa.jpg"),
    (0.25, 0.74),
    [(0.02, 0.27), (0.27, 0.50), (0.50, 0.73), (0.73, 0.98)],
    ["front", "threeq", "side", "back"],
    "masa",
    tol=24,
)
split_sheet_valleys(
    os.path.join(REFS, "karakter_koca_ayi.jpg"),
    (0.24, 0.672),
    [(0.02, 0.26), (0.26, 0.52), (0.52, 0.71), (0.71, 0.98)],
    ["front", "threeq", "side", "back"],
    "ayi",
    tol=22,
)

files = sorted(os.listdir(SPR))
cols = 4
rows = (len(files) + cols - 1) // cols
cw, ch = 280, 320
board = np.zeros((rows * ch, cols * cw, 3), dtype=np.uint8)
for y in range(board.shape[0]):
    for x in range(board.shape[1]):
        board[y, x] = (170, 210, 170) if ((x // 20 + y // 20) % 2 == 0) else (130, 170, 130)
for i, fn in enumerate(files):
    im = Image.open(os.path.join(SPR, fn)).convert("RGBA")
    im.thumbnail((cw - 20, ch - 40), Image.LANCZOS)
    arr = np.array(im)
    r, c = divmod(i, cols)
    oy = r * ch + (ch - 24 - arr.shape[0]) // 2
    ox = c * cw + (cw - arr.shape[1]) // 2
    a = arr[:, :, 3:4] / 255.0
    patch = board[oy:oy+arr.shape[0], ox:ox+arr.shape[1]]
    board[oy:oy+arr.shape[0], ox:ox+arr.shape[1]] = (arr[:, :, :3] * a + patch * (1 - a)).astype(np.uint8)
    cv2.putText(board, fn[:-4], (c * cw + 8, r * ch + ch - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 2)
    cv2.putText(board, fn[:-4], (c * cw + 8, r * ch + ch - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
Image.fromarray(board).save(os.path.join(ASSETS, "sprites_preview.jpg"), quality=90)
print("Preview saved")
