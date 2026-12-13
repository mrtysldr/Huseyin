import os
import subprocess
import glob

ROOT = "/home/antigravity/mrtysldr/Huseyin"
IN_DIR = os.path.join(ROOT, "sahneler")
TMP = "/tmp/stitch_norm"
os.makedirs(TMP, exist_ok=True)
OUT_MP4 = os.path.join(ROOT, "huseyin_kerim_kar_macerasi_final.mp4")
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_R = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

clips = sorted(glob.glob(os.path.join(IN_DIR, "sahne_*.mp4")))
assert len(clips) == 15, f"Expected 15 clips, found {len(clips)}"

# Step 1: Normalize audio loudness and ensure identical 1280x720 24fps yuv420p + 48kHz stereo per clip
norm_clips = []
for idx, src in enumerate(clips, 1):
    dst = os.path.join(TMP, f"norm_{idx:02d}.mp4")
    norm_clips.append(dst)
    vf = "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,fps=24,format=yuv420p"
    if idx == 1:
        # Gentle fade-in + title overlay from 0.6s to 4.2s
        vf += (
            ",fade=t=in:st=0:d=0.6"
            ",drawbox=x=180:y=46:w=920:h=118:color=0x14203c@0.68:t=fill:enable='between(t,0.6,4.2)'"
            f",drawtext=fontfile={FONT_B}:text='KAR TOPU MACERASI':fontcolor=0xffe887:fontsize=40:"
            "borderw=2:bordercolor=black:x=(w-text_w)/2:y=66:enable='between(t,0.6,4.2)'"
            f",drawtext=fontfile={FONT_R}:text='Maşa, Koca Ayı, Hüseyin ve Kerim':fontcolor=white:fontsize=24:"
            "borderw=1:bordercolor=black:x=(w-text_w)/2:y=118:enable='between(t,0.6,4.2)'"
        )
    elif idx == 15:
        # Gentle SON overlay near end (8.0s..10.0s) + smooth fade-out at 9.2s..10.0s
        vf += (
            ",drawbox=x=320:y=280:w=640:h=150:color=0x14203c@0.72:t=fill:enable='gte(t,8.0)'"
            f",drawtext=fontfile={FONT_B}:text='SON':fontcolor=0xffe887:fontsize=48:"
            "borderw=2:bordercolor=black:x=(w-text_w)/2:y=302:enable='gte(t,8.0)'"
            f",drawtext=fontfile={FONT_R}:text='Hüseyin ve Kerim’in Kış Masalı':fontcolor=white:fontsize=24:"
            "borderw=1:bordercolor=black:x=(w-text_w)/2:y=370:enable='gte(t,8.0)'"
            ",fade=t=out:st=9.2:d=0.8"
        )

    af = "loudnorm=I=-16:TP=-1.5:LRA=8,aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
    if idx == 1:
        af += ",afade=t=in:st=0:d=0.5"
    elif idx == 15:
        af += ",afade=t=out:st=9.1:d=0.9"

    if idx == 15 or not os.path.exists(dst):
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error", "-i", src,
            "-vf", vf, "-af", af,
            "-c:v", "libx264", "-preset", "fast", "-crf", "16", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k",
            dst,
        ], check=True)
    print(f"Normalized {idx:02d}/15", flush=True)

# Step 2: Stitch with smooth 0.22s fade transitions (xfade + acrossfade)
def get_dur(p):
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", p
    ]).decode().strip()
    return float(out)

durs = [get_dur(p) for p in norm_clips]
D = 0.22  # short smooth dissolve so dialogue at clip boundaries stays crisp

inputs = []
for p in norm_clips:
    inputs.extend(["-i", p])

v_filters = []
a_filters = []
cur_v = "[0:v]"
cur_a = "[0:a]"
offset = durs[0] - D

for i in range(1, len(norm_clips)):
    out_v = f"[v{i}]" if i < len(norm_clips) - 1 else "[vout]"
    out_a = f"[a{i}]" if i < len(norm_clips) - 1 else "[aout]"
    v_filters.append(f"{cur_v}[{i}:v]xfade=transition=fade:duration={D}:offset={offset:.4f}{out_v}")
    a_filters.append(f"{cur_a}[{i}:a]acrossfade=d={D}:c1=tri:c2=tri{out_a}")
    cur_v = out_v
    cur_a = out_a
    offset += durs[i] - D

filter_complex = ";".join(v_filters + a_filters)

subprocess.run([
    "ffmpeg", "-y", "-loglevel", "error",
    *inputs,
    "-filter_complex", filter_complex,
    "-map", "[vout]", "-map", "[aout]",
    "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
    "-c:a", "aac", "-b:a", "192k",
    "-movflags", "+faststart",
    OUT_MP4,
], check=True)

print("FINAL VIDEO:", OUT_MP4, "size MB:", round(os.path.getsize(OUT_MP4) / (1024 * 1024), 2))
