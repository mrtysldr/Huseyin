import json
import math
import os
import subprocess
import sys
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(ROOT, "assets")
SPR = os.path.join(ASSETS, "sprites")
OUT_MP4 = os.path.join(os.path.dirname(ROOT), "masa_koca_ayi_huseyin_kerim.mp4")

W, H = 1280, 720
FPS = 24
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

SPK_META = {
    "masha":   ("Maşa",     (225, 65, 130)),
    "bear":    ("Koca Ayı", (155, 92, 46)),
    "huseyin": ("Hüseyin",  (42, 128, 218)),
    "kerim":   ("Kerim",    (225, 158, 34)),
}


def clamp(v, a, b):
    return max(a, min(b, v))


def smooth(u):
    u = clamp(u, 0.0, 1.0)
    return u * u * (3.0 - 2.0 * u)


def lerp(a, b, u):
    return a + (b - a) * u


def kf_eval(kfs, t, ease=True):
    if t <= kfs[0][0]:
        return kfs[0][1:]
    if t >= kfs[-1][0]:
        return kfs[-1][1:]
    for i in range(len(kfs) - 1):
        a, b = kfs[i], kfs[i + 1]
        if a[0] <= t < b[0]:
            u = (t - a[0]) / max(1e-6, (b[0] - a[0]))
            if ease:
                u = smooth(u)
            return tuple(lerp(a[k], b[k], u) for k in range(1, len(a)))
    return kfs[-1][1:]


# Load backgrounds as BGR numpy arrays at 1344x756 (higher res for smooth zoom/pan)
def load_bg(name):
    im = Image.open(os.path.join(ASSETS, name)).convert("RGB")
    return cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR)


BGS = {
    "room": load_bg("bg_ev_ici.jpg"),
    "yard": load_bg("bg_kar_bahce.jpg"),
    "forest": load_bg("bg_orman_yolu.jpg"),
    "sunset": load_bg("bg_gun_batimi.jpg"),
}

# Load sprites as BGRA numpy arrays
SPRITES = {}
for fn in os.listdir(SPR):
    if fn.endswith(".png"):
        im = Image.open(os.path.join(SPR, fn)).convert("RGBA")
        arr = np.array(im)
        bgra = cv2.cvtColor(arr, cv2.COLOR_RGBA2BGRA)
        SPRITES[fn[:-4]] = bgra


def render_bg_cam(bg, cx=672.0, cy=378.0, zoom=1.0):
    """Crop/scale 1344x756 background around (cx, cy) with zoom -> 1280x720."""
    bh, bw = bg.shape[:2]
    vw = W / zoom
    vh = H / zoom
    x0 = clamp(cx - vw * 0.5, 0, bw - vw)
    y0 = clamp(cy - vh * 0.5, 0, bh - vh)
    M = np.float32([[zoom, 0, -x0 * zoom], [0, zoom, -y0 * zoom]])
    return cv2.warpAffine(bg, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def composite_sprite(canvas, sprite_key, x, foot_y, target_h, flip=False, rot_deg=0.0, sx=1.0, sy=1.0, alpha=1.0, shadow=True, cam=(672.0, 378.0, 1.0)):
    """Place sprite anchored at bottom-center (x, foot_y) in world coords (1344x756 space) with camera transform."""
    if alpha <= 0.01:
        return
    sp = SPRITES[sprite_key]
    if flip:
        sp = cv2.flip(sp, 1)

    # Convert world coords -> screen coords
    cx_cam, cy_cam, zoom = cam
    vw, vh = W / zoom, H / zoom
    x0_cam = clamp(cx_cam - vw * 0.5, 0, 1344 - vw)
    y0_cam = clamp(cy_cam - vh * 0.5, 0, 756 - vh)

    scr_x = (x - x0_cam) * zoom
    scr_y = (foot_y - y0_cam) * zoom
    scr_h = target_h * zoom

    sh, sw = sp.shape[:2]
    scale_base = scr_h / max(1, sh)
    nw = max(4, int(round(sw * scale_base * sx)))
    nh = max(4, int(round(sh * scale_base * sy)))

    # Soft ground contact shadow
    if shadow:
        sh_w = int(nw * 0.42)
        sh_h = max(4, int(nw * 0.11))
        ix, iy = int(round(scr_x)), int(round(scr_y))
        x1, x2 = max(0, ix - sh_w), min(W, ix + sh_w)
        y1, y2 = max(0, iy - sh_h), min(H, iy + sh_h)
        if x2 > x1 and y2 > y1:
            yy, xx = np.ogrid[y1:y2, x1:x2]
            dist2 = ((xx - ix) / max(1.0, sh_w)) ** 2 + ((yy - iy) / max(1.0, sh_h)) ** 2
            smask = np.clip(1.0 - dist2, 0.0, 1.0) ** 1.6 * 0.32 * alpha
            roi = canvas[y1:y2, x1:x2].astype(np.float32)
            canvas[y1:y2, x1:x2] = (roi * (1.0 - smask[:, :, None])).astype(np.uint8)

    resized = cv2.resize(sp, (nw, nh), interpolation=cv2.INTER_AREA if scale_base < 1 else cv2.INTER_LINEAR)

    if abs(rot_deg) > 0.2:
        # Rotate around bottom-center pivot
        pad = int(max(nw, nh) * 0.35)
        padded = cv2.copyMakeBorder(resized, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(0, 0, 0, 0))
        ph, pw = padded.shape[:2]
        pivot = (pw * 0.5, pad + nh * 0.92)
        M = cv2.getRotationMatrix2D(pivot, -rot_deg, 1.0)
        resized = cv2.warpAffine(padded, M, (pw, ph), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
        anchor_x = int(round(scr_x - pw * 0.5))
        anchor_y = int(round(scr_y - (pad + nh)))
        nh, nw = resized.shape[:2]
    else:
        anchor_x = int(round(scr_x - nw * 0.5))
        anchor_y = int(round(scr_y - nh))

    # Clip to canvas
    cx0, cy0 = max(0, anchor_x), max(0, anchor_y)
    cx1, cy1 = min(W, anchor_x + nw), min(H, anchor_y + nh)
    if cx1 <= cx0 or cy1 <= cy0:
        return
    sx0, sy0 = cx0 - anchor_x, cy0 - anchor_y
    sx1, sy1 = sx0 + (cx1 - cx0), sy0 + (cy1 - cy0)

    patch = resized[sy0:sy1, sx0:sx1]
    a = (patch[:, :, 3:4].astype(np.float32) / 255.0) * alpha
    dst = canvas[cy0:cy1, cx0:cx1].astype(np.float32)
    src_bgr = patch[:, :, :3].astype(np.float32)
    canvas[cy0:cy1, cx0:cx1] = np.clip(src_bgr * a + dst * (1.0 - a), 0, 255).astype(np.uint8)


def world_to_screen(x, y, cam):
    cx_cam, cy_cam, zoom = cam
    vw, vh = W / zoom, H / zoom
    x0 = clamp(cx_cam - vw * 0.5, 0, 1344 - vw)
    y0 = clamp(cy_cam - vh * 0.5, 0, 756 - vh)
    return (x - x0) * zoom, (y - y0) * zoom


def draw_snowball(canvas, x, y, r_world, cam, trail=None):
    sx, sy = world_to_screen(x, y, cam)
    r = max(3, int(round(r_world * cam[2])))
    if trail:
        for tx, ty, tr, ta in trail:
            tsx, tsy = world_to_screen(tx, ty, cam)
            cv2.circle(canvas, (int(tsx), int(tsy)), max(2, int(tr * cam[2])), (250, 252, 255), -1, cv2.LINE_AA)
    cv2.circle(canvas, (int(sx), int(sy)), r, (245, 250, 255), -1, cv2.LINE_AA)
    cv2.circle(canvas, (int(sx - r * 0.25), int(sy - r * 0.25)), max(1, int(r * 0.38)), (255, 255, 255), -1, cv2.LINE_AA)
    cv2.circle(canvas, (int(sx), int(sy)), r, (195, 215, 235), 1, cv2.LINE_AA)


def draw_snow_splat(canvas, x, y, t_since, cam, seed=1):
    if t_since < 0 or t_since > 0.75:
        return
    rng = np.random.default_rng(seed)
    sx, sy = world_to_screen(x, y, cam)
    z = cam[2]
    alpha = 1.0 - t_since / 0.75
    for i in range(22):
        ang = rng.uniform(0, 2 * math.pi)
        spd = rng.uniform(45, 190) * z
        px = int(sx + math.cos(ang) * spd * t_since)
        py = int(sy + math.sin(ang) * spd * t_since + 180 * z * (t_since ** 2))
        pr = max(2, int(rng.uniform(3, 8) * z * alpha))
        if 0 <= px < W and 0 <= py < H:
            cv2.circle(canvas, (px, py), pr, (250, 253, 255), -1, cv2.LINE_AA)


def draw_falling_snow(canvas, t, count=85, wind=22.0, clip_rect=None):
    rng = np.random.default_rng(77)
    xs0 = rng.uniform(0, W, count)
    ys0 = rng.uniform(0, H, count)
    spds = rng.uniform(45, 120, count)
    radii = rng.uniform(1.5, 4.4, count)
    phases = rng.uniform(0, 6.28, count)
    for i in range(count):
        x = int((xs0[i] + t * wind + 18 * math.sin(t * 1.8 + phases[i])) % W)
        y = int((ys0[i] + t * spds[i]) % H)
        if clip_rect:
            rx0, ry0, rx1, ry1 = clip_rect
            if not (rx0 <= x <= rx1 and ry0 <= y <= ry1):
                continue
        r = max(1, int(radii[i]))
        cv2.circle(canvas, (x, y), r, (245, 250, 255), -1, cv2.LINE_AA)


def draw_room_fx(canvas, t, cam):
    # Snow falling visible inside cabin window (world x ~ 145..395, y ~ 95..310)
    wx0, wy0 = world_to_screen(145, 95, cam)
    wx1, wy1 = world_to_screen(395, 310, cam)
    draw_falling_snow(canvas, t, count=36, wind=14.0, clip_rect=(wx0, wy0, wx1, wy1))

    # Fireplace warm flicker (world x ~ 795, y ~ 475)
    fx, fy = world_to_screen(795, 475, cam)
    flicker = 0.85 + 0.15 * math.sin(t * 14.0) + 0.08 * math.cos(t * 23.0)
    rad = int(125 * cam[2] * flicker)
    if rad > 10:
        overlay = canvas.copy()
        cv2.circle(overlay, (int(fx), int(fy)), rad, (75, 165, 255), -1)
        cv2.addWeighted(overlay, 0.12 * flicker, canvas, 1.0 - 0.12 * flicker, 0, canvas)

    # TV colorful flicker light from right (world x ~ 1080, y ~ 480)
    tx, ty = world_to_screen(1080, 480, cam)
    tv_pulse = 0.5 + 0.5 * math.sin(t * 7.5 + math.sin(t * 3.1))
    col = (240, 190, 110) if int(t * 2.5) % 2 == 0 else (210, 230, 130)
    overlay = canvas.copy()
    cv2.circle(overlay, (int(tx - 60 * cam[2]), int(ty)), int(220 * cam[2]), col, -1)
    cv2.addWeighted(overlay, 0.06 + 0.06 * tv_pulse, canvas, 1.0 - (0.06 + 0.06 * tv_pulse), 0, canvas)


def draw_chimney_smoke(canvas, t, cam, world_x=978, world_y=92):
    sx, sy = world_to_screen(world_x, world_y, cam)
    z = cam[2]
    for i in range(6):
        age = (t * 0.45 + i / 6.0) % 1.0
        px = int(sx + age * 45 * z + 8 * math.sin(t * 2 + i))
        py = int(sy - age * 115 * z)
        pr = int((12 + age * 26) * z)
        al = (1.0 - age) * 0.35
        if 0 <= px < W and 0 <= py < H and pr > 2:
            ov = canvas.copy()
            cv2.circle(ov, (px, py), pr, (238, 240, 245), -1, cv2.LINE_AA)
            cv2.addWeighted(ov, al, canvas, 1.0 - al, 0, canvas)


def draw_sparkle_burst(canvas, t_since, cx, cy, cam):
    if t_since < 0 or t_since > 1.8:
        return
    sx, sy = world_to_screen(cx, cy, cam)
    rng = np.random.default_rng(55)
    for i in range(32):
        ang = rng.uniform(0, 6.28)
        r = t_since * rng.uniform(80, 260) * cam[2]
        px = int(sx + math.cos(ang) * r)
        py = int(sy + math.sin(ang) * r - 40 * t_since)
        col = [(100, 230, 255), (255, 210, 120), (255, 130, 210), (255, 255, 255)][i % 4]
        sz = max(2, int((1 - t_since / 1.8) * 8))
        if 0 <= px < W and 0 <= py < H:
            cv2.circle(canvas, (px, py), sz, col, -1, cv2.LINE_AA)


# PIL font cache & UI overlays
_F_SUB = ImageFont.truetype(FONT_BOLD, 25)
_F_TAG = ImageFont.truetype(FONT_BOLD, 20)
_F_TTL = ImageFont.truetype(FONT_BOLD, 42)
_F_SUBT = ImageFont.truetype(FONT_REG, 24)


def draw_subtitle_and_speaker(canvas, cur_line):
    if not cur_line:
        return canvas
    spk = cur_line["spk"]
    name, rgb = SPK_META[spk]
    text = cur_line["text"]

    pil = Image.fromarray(cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)).convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    # Bottom semi-transparent bar
    d.rectangle([0, H - 96, W, H], fill=(12, 18, 32, 165))
    # Speaker badge above/left of text
    badge_w = int(d.textlength(name, font=_F_TAG)) + 28
    bx0 = 40
    by0 = H - 114
    d.rounded_rectangle([bx0, by0, bx0 + badge_w, by0 + 34], radius=14, fill=(*rgb, 240), outline=(255, 255, 255, 230), width=2)
    d.text((bx0 + 14, by0 + 5), name, font=_F_TAG, fill=(255, 255, 255, 255))

    # Wrap subtitle text if needed
    words = text.split()
    lines = []
    cur = ""
    for w in words:
        cand = (cur + " " + w).strip()
        if d.textlength(cand, font=_F_SUB) <= W - 90:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)

    y_text = H - 72 if len(lines) == 1 else H - 82
    for idx, ln in enumerate(lines[:2]):
        lw = d.textlength(ln, font=_F_SUB)
        tx = (W - lw) / 2
        ty = y_text + idx * 32
        d.text((tx + 2, ty + 2), ln, font=_F_SUB, fill=(0, 0, 0, 220))
        d.text((tx, ty), ln, font=_F_SUB, fill=(255, 255, 255, 255))

    out = Image.alpha_composite(pil, ov).convert("RGB")
    return cv2.cvtColor(np.array(out), cv2.COLOR_RGB2BGR)


def draw_card(canvas, title, subtitle, alpha):
    if alpha <= 0.01:
        return canvas
    pil = Image.fromarray(cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)).convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    a255 = int(235 * alpha)
    d.rounded_rectangle([120, H // 2 - 92, W - 120, H // 2 + 88], radius=28, fill=(20, 32, 60, int(195 * alpha)), outline=(255, 220, 120, a255), width=4)
    tw = d.textlength(title, font=_F_TTL)
    d.text(((W - tw) / 2 + 3, H // 2 - 58 + 3), title, font=_F_TTL, fill=(0, 0, 0, a255))
    d.text(((W - tw) / 2, H // 2 - 58), title, font=_F_TTL, fill=(255, 232, 135, a255))
    sw = d.textlength(subtitle, font=_F_SUBT)
    d.text(((W - sw) / 2, H // 2 + 16), subtitle, font=_F_SUBT, fill=(240, 248, 255, a255))
    out = Image.alpha_composite(pil, ov).convert("RGB")
    return cv2.cvtColor(np.array(out), cv2.COLOR_RGB2BGR)


def main():
    tl = json.load(open(os.path.join(ROOT, "timeline.json"), encoding="utf-8"))
    events = tl["events"]
    total = tl["total"]
    ev_by_id = {e["id"]: e for e in events}

    def ts(eid):
        return ev_by_id[eid]["start"]

    def te(eid):
        return ev_by_id[eid]["end"]

    # Important milestone times derived dynamically from timeline.json
    T_ROOM_START = ts("intro_room")
    T_LOOK_WIN = ts("look_win")
    T_DRESS = ts("dress_up")
    T_YARD_START = ts("go_out")
    T_THROW1 = ts("throw1")
    T_THROW2 = ts("throw2")
    T_THROW3 = ts("throw3")
    T_CHASE = ts("chase")
    T_HIT_BEAR = ts("hit_bear")
    T_GET_SLED = ts("get_sled")
    T_SLED_START = ts("sled_ride1")
    T_SUNSET_START = ts("walk_home")
    T_PORCH_WAVE = ts("porch_wave")
    T_END = ts("end")

    def active_line(t):
        for e in events:
            if e["type"] == "line" and e["start"] <= t <= e["end"]:
                idx = clamp(int((t - e["start"]) * FPS), 0, len(e["env"]) - 1)
                return e, e["env"][idx]
        return None, 0.0

    def render_frame(t):
        cur_line, voice_env = active_line(t)
        spk = cur_line["spk"] if cur_line else None

        def talk_mod(who):
            if spk == who:
                return 1.0 + 0.04 * voice_env, 1.0 - 0.03 * voice_env, 4.0 * math.sin(t * 22.0) * voice_env
            return 1.0 + 0.012 * math.sin(t * 2.5), 1.0 - 0.012 * math.sin(t * 2.5), 0.0

        # =========================================================
        # SCENE 0: TITLE CARD
        # =========================================================
        if t < T_ROOM_START:
            u = t / T_ROOM_START
            cam = (672.0, 360.0, 1.0 + 0.10 * smooth(u))
            canvas = render_bg_cam(BGS["yard"], *cam)
            draw_chimney_smoke(canvas, t, cam)
            draw_falling_snow(canvas, t, count=95, wind=20.0)
            a_card = smooth(t / 0.6) * (1.0 - smooth((t - (T_ROOM_START - 0.6)) / 0.6))
            canvas = draw_card(canvas, "KAR TOPU MACERASI", "Maşa, Koca Ayı, Hüseyin ve Kerim", a_card)
            # Fade out into room at very end
            if t > T_ROOM_START - 0.4:
                f = smooth((t - (T_ROOM_START - 0.4)) / 0.4)
                canvas = (canvas.astype(np.float32) * (1.0 - f)).astype(np.uint8)
            return canvas

        # =========================================================
        # SCENE 1: COZY LIVING ROOM (TV -> WINDOW -> CONVINCE BEAR -> DRESS UP)
        # =========================================================
        elif t < T_YARD_START:
            # Camera choreography
            cam_kfs = [
                (T_ROOM_START, 560, 410, 1.05),
                (T_LOOK_WIN - 0.5, 530, 415, 1.08),
                (T_LOOK_WIN + 0.6, 360, 340, 1.24),  # Zoom toward window & Maşa pointing
                (ts("A6"), 500, 400, 1.18),          # Maşa & Bear arguing
                (ts("A9"), 430, 420, 1.20),          # Hüseyin & Kerim begging
                (ts("A11"), 530, 405, 1.12),         # Bear agrees
                (T_YARD_START, 540, 400, 1.08),
            ]
            cam = kf_eval(cam_kfs, t)
            canvas = render_bg_cam(BGS["room"], *cam)
            draw_room_fx(canvas, t, cam)

            dressed = t >= (T_DRESS + 1.0)

            # Positions in 1344x756 room space:
            # Bear stands on colorful rug facing TV (x=1080), turns left toward Maşa when arguing
            bear_pos = kf_eval([
                (T_ROOM_START, 690, 635),
                (ts("A6"), 675, 635),
                (T_YARD_START, 675, 635),
            ], t)
            bear_pose = "ayi_threeq"
            bear_flip = False
            if spk == "bear":
                bear_pose = "ayi_front"
            elif t >= ts("A6") and t < ts("A11"):
                bear_pose = "ayi_threeq"
                bear_flip = True

            # Huseyin stands beside sofa facing TV, turns front when speaking
            hus_pos = kf_eval([
                (T_ROOM_START, 505, 622),
                (ts("A9"), 515, 625),
                (T_DRESS, 515, 625),
                (T_YARD_START - 0.1, 575, 615),
            ], t)
            hus_pose = "huseyin_kis" if dressed else ("huseyin_ev_front" if spk == "huseyin" else "huseyin_ev_threeq")
            hus_flip = False

            # Kerim stands on rug in front
            ker_pos = kf_eval([
                (T_ROOM_START, 405, 646),
                (ts("A9"), 425, 646),
                (T_DRESS, 425, 646),
                (T_YARD_START - 0.1, 495, 632),
            ], t)
            ker_pose = "kerim_kis" if dressed else ("kerim_ev_happy" if (spk == "kerim" or t >= T_DRESS) else "kerim_ev_front")
            ker_flip = False

            # Masha stands in front of sofa left, hops up onto sofa to look out window at T_LOOK_WIN, hops over to Bear at A7
            masha_pos = kf_eval([
                (T_ROOM_START, 310, 628),
                (T_LOOK_WIN, 310, 628),
                (T_LOOK_WIN + 0.6, 285, 535),  # Hops onto sofa cushion by window!
                (ts("A6"), 360, 624),
                (ts("A7"), 530, 628),          # Runs over to Bear to plead
                (ts("A11"), 495, 628),
                (T_DRESS + 0.8, 395, 628),
                (T_YARD_START - 0.1, 520, 615),
            ], t)
            if t >= T_LOOK_WIN and t < ts("A6"):
                masha_pose = "masa_side"
                masha_flip = True
            elif spk == "masha":
                masha_pose = "masa_front"
                masha_flip = False
            else:
                masha_pose = "masa_threeq"
                masha_flip = False

            # Add lively bounces & shakes
            def draw_room_char(key, who, pos, h, flip, extra_hop=0.0, shake=0.0):
                sx, sy, rot = talk_mod(who)
                if spk == who:
                    extra_hop += abs(math.sin(t * 11.0)) * 8.0 * voice_env
                composite_sprite(canvas, key, pos[0], pos[1] - extra_hop, h, flip=flip, rot_deg=rot + shake, sx=sx, sy=sy, cam=cam)

            bear_shake = 6.0 * math.sin(t * 15.0) if (ts("A6") <= t <= te("A6") or ts("A8") <= t <= te("A8")) else 0.0
            masha_hop = abs(math.sin(t * 12.0)) * 22.0 if (T_LOOK_WIN <= t <= T_LOOK_WIN + 1.5 or ts("A12") <= t <= T_YARD_START) else 0.0
            ker_hop = abs(math.sin(t * 10.0)) * 16.0 if (ts("A3") <= t <= te("A3") or ts("A10") <= t <= te("A10") or t >= T_DRESS + 1.0) else 0.0
            hus_hop = abs(math.sin(t * 9.0)) * 14.0 if (t >= T_DRESS + 1.0) else 0.0

            draw_list = [
                (masha_pos[1], lambda: draw_room_char(masha_pose, "masha", masha_pos, 205, masha_flip, masha_hop)),
                (hus_pos[1],   lambda: draw_room_char(hus_pose, "huseyin", hus_pos, 255, hus_flip, hus_hop)),
                (bear_pos[1],  lambda: draw_room_char(bear_pose, "bear", bear_pos, 375, bear_flip, 0.0, bear_shake)),
                (ker_pos[1],   lambda: draw_room_char(ker_pose, "kerim", ker_pos, 178, ker_flip, ker_hop)),
            ]
            draw_list.sort(key=lambda item: item[0])
            for _, fn in draw_list:
                fn()

            if T_DRESS + 0.7 <= t <= T_DRESS + 2.5:
                draw_sparkle_burst(canvas, t - (T_DRESS + 0.7), 445, 510, cam)

            if t < T_ROOM_START + 0.45:
                f = smooth((t - T_ROOM_START) / 0.45)
                canvas = (canvas.astype(np.float32) * f).astype(np.uint8)
            if t > T_YARD_START - 0.45:
                f = smooth((t - (T_YARD_START - 0.45)) / 0.45)
                canvas = (canvas.astype(np.float32) * (1.0 - f)).astype(np.uint8)

        # =========================================================
        # SCENE 2: SNOWY YARD (SNOWBALL FIGHT + BRINGING OUT SLED)
        # =========================================================
        elif t < T_SLED_START:
            cam_kfs = [
                (T_YARD_START, 672, 390, 1.02),
                (ts("C1"), 672, 415, 1.06),
                (ts("C5"), 630, 425, 1.10),
                (ts("C7"), 700, 405, 1.08),
                (T_GET_SLED, 580, 415, 1.05),
                (ts("D2"), 560, 435, 1.12),
                (T_SLED_START, 600, 430, 1.08),
            ]
            cam = kf_eval(cam_kfs, t)
            canvas = render_bg_cam(BGS["yard"], *cam)
            draw_chimney_smoke(canvas, t, cam)

            # Bear grounded firmly on snowy ground beside porch, then walks to shed
            bear_pos = kf_eval([
                (T_YARD_START, 755, 555),
                (ts("C4"), 855, 645),
                (T_HIT_BEAR + 1.0, 855, 645),
                (ts("C12") + 2.0, 540, 625),
                (T_GET_SLED, 280, 600),
                (ts("D1"), 410, 652),
                (ts("D5"), 385, 655),
                (T_SLED_START, 305, 655),
            ], t)

            sled_visible = t >= T_GET_SLED + 0.5
            sled_pos = kf_eval([
                (T_GET_SLED + 0.5, 340, 610),
                (ts("D1"), 615, 670),
                (ts("D5"), 595, 670),
                (T_SLED_START, 520, 670),
            ], t)

            hus_pos = kf_eval([
                (T_YARD_START, 735, 555),
                (T_YARD_START + 1.6, 895, 655),
                (T_THROW1, 905, 655),
                (T_THROW3 + 0.8, 880, 655),
                (T_CHASE, 660, 665),
                (ts("C8"), 780, 660),
                (ts("D2"), 760, 660),
                (ts("D2") + 1.5, 580, 625),     # On sled front!
                (T_SLED_START, 488, 625),
            ], t)

            ker_pos = kf_eval([
                (T_YARD_START, 735, 555),
                (T_YARD_START + 2.0, 560, 678),
                (T_THROW3, 540, 678),
                (T_CHASE, 430, 672),
                (ts("C8"), 590, 672),
                (ts("D2") + 1.5, 610, 675),
                (ts("D3"), 638, 622),           # On sled middle!
                (T_SLED_START, 548, 622),
            ], t)

            masha_pos = kf_eval([
                (T_YARD_START, 735, 555),
                (T_YARD_START + 1.4, 410, 648),
                (T_THROW1 + 0.6, 360, 640),
                (T_THROW2, 430, 648),
                (ts("C8"), 480, 655),
                (ts("D2") + 2.2, 692, 624),     # On sled back!
                (T_SLED_START, 604, 624),
            ], t)

            bear_flip = (t >= T_GET_SLED and t < ts("D1")) or t >= ts("D5")
            if t >= T_GET_SLED and t < ts("D1"):
                bear_pose = "ayi_side"
                bear_flip = False
            elif t >= ts("D5"):
                bear_pose = "ayi_side"
                bear_flip = True
            elif spk == "bear":
                bear_pose = "ayi_front"
                bear_flip = False
            else:
                bear_pose = "ayi_threeq"
                bear_flip = True

            if t >= ts("D2") + 2.2:
                masha_pose, masha_flip = "masa_threeq", True
            elif spk == "masha":
                masha_pose, masha_flip = "masa_front", False
            else:
                masha_pose, masha_flip = "masa_threeq", False

            hus_flip = t < ts("D2") + 1.5
            ker_flip = t >= ts("D3")

            # Draw sled BEFORE kids seated on top of it (z_key = sled_pos[1] - 60 once boarding begins)
            items = []
            if sled_visible:
                sled_z = sled_pos[1] - 60 if t >= ts("D2") else sled_pos[1]
                items.append((sled_z, lambda: composite_sprite(canvas, "kizak", sled_pos[0], sled_pos[1], 150, flip=False, rot_deg=math.sin(t * 8) * 1.2 if t >= T_SLED_START - 0.5 else 0.0, cam=cam)))

            def add_char(key, who, pos, h, flip, hop_extra=0.0, rot_extra=0.0, shadow=True, z_bias=0.0):
                sx, sy, rot = talk_mod(who)
                if spk == who:
                    hop_extra += abs(math.sin(t * 10.0)) * 7.0 * voice_env
                items.append((pos[1] + z_bias, lambda k=key, p=pos, hh=h, fl=flip, he=hop_extra, re=rot_extra + rot, ss=sx, syy=sy, sh=shadow:
                              composite_sprite(canvas, k, p[0], p[1] - he, hh, flip=fl, rot_deg=re, sx=ss, sy=syy, shadow=sh, cam=cam)))

            m_hop = abs(math.sin(t * 10)) * 12 if (T_YARD_START <= t <= T_YARD_START + 2 or ts("C6") <= t <= te("C6")) else 0
            b_shake = 5.0 * math.sin(t * 18) if (T_HIT_BEAR + 0.9 <= t <= te("C8")) else 0
            add_char(bear_pose, "bear", bear_pos, 330, bear_flip, 0, b_shake)
            add_char(masha_pose, "masha", masha_pos, 175 if t >= ts("D2") + 2.2 else 185, masha_flip, m_hop, 0, shadow=(t < ts("D2") + 2.2))
            add_char("huseyin_kis", "huseyin", hus_pos, 205 if t >= ts("D2") + 1.5 else 225, hus_flip, 0, 0, shadow=(t < ts("D2") + 1.5))
            add_char("kerim_kis", "kerim", ker_pos, 154 if t >= ts("D3") else 165, ker_flip, abs(math.sin(t * 11)) * 9 if t < ts("D3") else 0, 0, shadow=(t < ts("D3")), z_bias=1.0)

            items.sort(key=lambda it: it[0])
            for _, fn in items:
                fn()

            def fly_snowball(t0, dur, p0, p1, arc=95, seed=1):
                if t0 <= t <= t0 + dur:
                    u = (t - t0) / dur
                    bx = lerp(p0[0], p1[0], u)
                    by = lerp(p0[1], p1[1], u) - math.sin(math.pi * u) * arc
                    trail = []
                    for k in range(1, 5):
                        uk = clamp(u - k * 0.04, 0, 1)
                        trail.append((lerp(p0[0], p1[0], uk), lerp(p0[1], p1[1], uk) - math.sin(math.pi * uk) * arc, 12 - k * 2, 0.5))
                    draw_snowball(canvas, bx, by, 14, cam, trail)
                if t >= t0 + dur:
                    draw_snow_splat(canvas, p1[0], p1[1], t - (t0 + dur), cam, seed=seed)

            fly_snowball(T_THROW1 + 0.2, 0.65, (870, 520), (410, 520), arc=90, seed=11)
            fly_snowball(T_THROW2 + 0.2, 0.65, (440, 535), (960, 490), arc=110, seed=22)
            fly_snowball(T_THROW3 + 0.15, 0.60, (550, 565), (880, 480), arc=85, seed=33)
            fly_snowball(T_HIT_BEAR + 0.2, 0.70, (580, 560), (855, 420), arc=130, seed=44)

            draw_falling_snow(canvas, t, count=95, wind=24.0)
            if t < T_YARD_START + 0.45:
                f = smooth((t - T_YARD_START) / 0.45)
                canvas = (canvas.astype(np.float32) * f).astype(np.uint8)
            if t > T_SLED_START - 0.45:
                f = smooth((t - (T_SLED_START - 0.45)) / 0.45)
                canvas = (canvas.astype(np.float32) * (1.0 - f)).astype(np.uint8)

        # =========================================================
        # SCENE 3: SNOWY FOREST SLED RIDE
        # =========================================================
        elif t < T_SUNSET_START:
            dur = T_SUNSET_START - T_SLED_START
            u = (t - T_SLED_START) / dur
            speed_mult = 1.6 if t < ts("D8") else 0.75
            cam = (
                672.0 + 28.0 * math.sin(u * math.pi * 1.5),
                390.0 - 20.0 * u,
                1.02 + 0.22 * smooth(u),
            )
            canvas = render_bg_cam(BGS["forest"], *cam)

            sled_x = lerp(845, 480, smooth(u))
            sled_y = 655 + 6.0 * math.sin(t * 9.0 * speed_mult)
            sled_tilt = 2.2 * math.sin(t * 6.5 * speed_mult)

            bear_x = sled_x - 230
            bear_hop = abs(math.sin(t * 7.5 * speed_mult)) * (14.0 if t < ts("D8") else 4.0)
            bear_tilt = -5.0 if t < ts("D8") else 3.0

            p1 = world_to_screen(bear_x + 32, sled_y - 118 - bear_hop, cam)
            p2 = world_to_screen(sled_x - 95, sled_y - 45, cam)
            cv2.line(canvas, (int(p1[0]), int(p1[1])), (int(p2[0]), int(p2[1])), (105, 76, 52), max(2, int(4 * cam[2])), cv2.LINE_AA)

            composite_sprite(canvas, "kizak", sled_x, sled_y, 155, flip=False, rot_deg=sled_tilt, cam=cam)

            sx_h, sy_h, r_h = talk_mod("huseyin")
            sx_k, sy_k, r_k = talk_mod("kerim")
            sx_m, sy_m, r_m = talk_mod("masha")
            composite_sprite(canvas, "huseyin_kis", sled_x - 28, sled_y - 44, 198, flip=True, rot_deg=sled_tilt + r_h, sx=sx_h, sy=sy_h, shadow=False, cam=cam)
            composite_sprite(canvas, "kerim_kis",   sled_x + 28, sled_y - 48, 150, flip=True, rot_deg=sled_tilt + r_k, sx=sx_k, sy=sy_k, shadow=False, cam=cam)
            composite_sprite(canvas, "masa_threeq", sled_x + 82, sled_y - 46, 168, flip=True, rot_deg=sled_tilt + r_m, sx=sx_m, sy=sy_m, shadow=False, cam=cam)

            sx_b, sy_b, r_b = talk_mod("bear")
            bear_sp = "ayi_front" if t >= ts("D8") else "ayi_side"
            composite_sprite(canvas, bear_sp, bear_x, sled_y - bear_hop, 325, flip=(bear_sp == "ayi_side"), rot_deg=bear_tilt + r_b, sx=sx_b, sy=sy_b, cam=cam)

            # Snow spray behind sled runners!
            if t < ts("D8"):
                for k in range(18):
                    age = (t * 2.2 + k / 18.0) % 1.0
                    sp_x = sled_x + 115 + age * 140
                    sp_y = sled_y - 12 - math.sin(math.pi * age) * 45 + (k % 5) * 4
                    sx_s, sy_s = world_to_screen(sp_x, sp_y, cam)
                    cv2.circle(canvas, (int(sx_s), int(sy_s)), max(2, int((1 - age) * 8)), (248, 252, 255), -1, cv2.LINE_AA)

            draw_falling_snow(canvas, t, count=110, wind=55.0 if t < ts("D8") else 18.0)
            if t < T_SLED_START + 0.45:
                f = smooth((t - T_SLED_START) / 0.45)
                canvas = (canvas.astype(np.float32) * f).astype(np.uint8)
            if t > T_SUNSET_START - 0.45:
                f = smooth((t - (T_SUNSET_START - 0.45)) / 0.45)
                canvas = (canvas.astype(np.float32) * (1.0 - f)).astype(np.uint8)

        # =========================================================
        # SCENE 4 & 5: SUNSET WALK HOME & PORCH GOODBYE -> END CARD
        # =========================================================
        else:
            cam_kfs = [
                (T_SUNSET_START, 672, 415, 1.04),
                (ts("E1"), 672, 405, 1.08),
                (T_PORCH_WAVE, 710, 390, 1.24),   # Closer on Maşa waving on porch
                (T_END, 700, 380, 1.15),
                (total, 672, 370, 1.00),          # Slow pull-back at ending
            ]
            cam = kf_eval(cam_kfs, t)
            canvas = render_bg_cam(BGS["sunset"], *cam)
            draw_chimney_smoke(canvas, t, cam)

            # Others walk to porch (x~735, y~540) and go inside before porch_wave
            alpha_others = 1.0 - smooth((t - (T_PORCH_WAVE - 1.2)) / 1.0)
            bear_pos = kf_eval([
                (T_SUNSET_START, 470, 670),
                (ts("E3"), 675, 590),
                (T_PORCH_WAVE, 735, 538),
            ], t)
            hus_pos = kf_eval([
                (T_SUNSET_START, 560, 675),
                (ts("E2"), 625, 600),
                (T_PORCH_WAVE, 725, 538),
            ], t)
            ker_pos = kf_eval([
                (T_SUNSET_START, 610, 680),
                (ts("E4"), 670, 620),
                (T_PORCH_WAVE, 725, 540),
            ], t)

            # Maşa walks slowly up, turns to camera at porch_wave, then goes inside at T_END
            masha_pos = kf_eval([
                (T_SUNSET_START, 520, 678),
                (ts("E1"), 610, 630),
                (T_PORCH_WAVE - 0.5, 695, 552),
                (T_END, 695, 552),
                (T_END + 1.0, 735, 538),
            ], t)
            alpha_masha = 1.0 - smooth((t - (T_END + 0.2)) / 0.8)

            # Empty sled resting beside porch
            if alpha_others > 0.05 or t < T_END + 1.0:
                composite_sprite(canvas, "kizak", 425, 612, 105, flip=False, cam=cam)

            if alpha_others > 0.01:
                sx_b, sy_b, r_b = talk_mod("bear")
                sx_h, sy_h, r_h = talk_mod("huseyin")
                sx_k, sy_k, r_k = talk_mod("kerim")
                composite_sprite(canvas, "ayi_threeq", bear_pos[0], bear_pos[1], 320, flip=False, rot_deg=r_b, sx=sx_b, sy=sy_b, alpha=alpha_others, cam=cam)
                composite_sprite(canvas, "huseyin_kis", hus_pos[0], hus_pos[1], 218, flip=False, rot_deg=r_h, sx=sx_h, sy=sy_h, alpha=alpha_others, cam=cam)
                composite_sprite(canvas, "kerim_kis", ker_pos[0], ker_pos[1], 160, flip=False, rot_deg=r_k, sx=sx_k, sy=sy_k, alpha=alpha_others, cam=cam)

            if alpha_masha > 0.01:
                sx_m, sy_m, r_m = talk_mod("masha")
                wave_tilt = 7.0 * math.sin(t * 7.5) if t >= T_PORCH_WAVE - 0.2 else 0.0
                m_pose = "masa_front" if t >= T_PORCH_WAVE - 0.4 else "masa_threeq"
                composite_sprite(canvas, m_pose, masha_pos[0], masha_pos[1], 185, flip=False, rot_deg=r_m + wave_tilt, sx=sx_m, sy=sy_m, alpha=alpha_masha, cam=cam)

            draw_falling_snow(canvas, t, count=85, wind=14.0)

            if t < T_SUNSET_START + 0.45:
                f = smooth((t - T_SUNSET_START) / 0.45)
                canvas = (canvas.astype(np.float32) * f).astype(np.uint8)

            if t >= T_END + 0.8:
                a_end = smooth((t - (T_END + 0.8)) / 1.0)
                if t > total - 1.2:
                    a_end *= (1.0 - smooth((t - (total - 1.2)) / 1.2))
                canvas = draw_card(canvas, "SON", "Hüseyin ve Kerim'in Kış Masalı", a_end)
                if t > total - 1.2:
                    f = smooth((t - (total - 1.2)) / 1.2)
                    canvas = (canvas.astype(np.float32) * (1.0 - f)).astype(np.uint8)

        canvas = draw_subtitle_and_speaker(canvas, cur_line)
        return canvas

    # CLI mode: --test renders key frames to assets/test_frames/
    if "--test" in sys.argv:
        tdir = os.path.join(ASSETS, "test_frames")
        os.makedirs(tdir, exist_ok=True)
        samples = [
            ("01_title", 1.5),
            ("02_tv", ts("A2") + 0.8),
            ("03_window", ts("A5") + 1.2),
            ("04_dressed", T_DRESS + 1.5),
            ("05_snowball", T_THROW3 + 0.4),
            ("06_hit_bear", T_HIT_BEAR + 1.0),
            ("07_get_sled", ts("D2") + 2.5),
            ("08_forest_sled", ts("D6") + 0.8),
            ("09_sunset_wave", ts("E5") + 1.2),
            ("10_end", T_END + 2.2),
        ]
        for label, tt in samples:
            fr = render_frame(tt)
            cv2.imwrite(os.path.join(tdir, f"{label}.jpg"), fr, [cv2.IMWRITE_JPEG_QUALITY, 92])
            print("Test frame:", label, f"t={tt:.2f}s")
        return

    # Full render -> pipe raw BGR frames directly into ffmpeg!
    n_frames = int(math.ceil(total * FPS))
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "bgr24",
        "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", tl["audio"],
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "medium", "-crf", "19",
        "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
        OUT_MP4,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for fi in range(n_frames):
        fr = render_frame(fi / FPS)
        proc.stdin.write(fr.tobytes())
        if fi % (FPS * 10) == 0:
            print(f"Rendered {fi}/{n_frames} frames ({fi/FPS:.0f}s / {total:.0f}s)", flush=True)
    proc.stdin.close()
    ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"ffmpeg failed with exit code {ret}")
    print("DONE! Video saved to:", OUT_MP4)


if __name__ == "__main__":
    main()
