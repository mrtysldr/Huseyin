import json
import os
import subprocess
import wave
import numpy as np
from gtts import gTTS

ROOT = os.path.dirname(os.path.abspath(__file__))
AUD = os.path.join(ROOT, "audio")
os.makedirs(AUD, exist_ok=True)
SR = 24000
FPS = 24
PAUSE = 0.22

# (pitch_factor, tempo_factor) applied to gTTS Turkish voice
VOICE_STYLE = {
    "masha":   (1.26, 1.15),
    "bear":    (0.76, 1.02),
    "huseyin": (1.11, 1.12),
    "kerim":   (1.34, 1.05),
}

SCRIPT = [
    ("G", "title", 3.6, "title"),
    ("G", "intro_room", 2.0, "room"),
    ("L", "A1", "masha",   "Ay, ne kadar komik bir çizgi film! Değil mi çocuklar?", "room"),
    ("L", "A2", "huseyin", "Evet Maşa, çok komik! Ben çok seviyorum.", "room"),
    ("L", "A3", "kerim",   "Tivi! Tivi! Ha ha ha!", "room"),
    ("L", "A4", "bear",    "Şşş, sessiz olun biraz çocuklar, ben de izliyorum.", "room"),
    ("G", "look_win", 1.1, "room"),
    ("L", "A5", "masha",   "Aaa, bakın! Dışarıda lapa lapa kar yağıyor! Hadi çocuklar, kar topu oynamaya gidelim!", "room"),
    ("L", "A6", "bear",    "Hayır hayır hayır! Hava çok soğuk, dışarı çıkmayalım.", "room"),
    ("L", "A7", "masha",   "Ama Koca Ayı, lütfen lütfen lütfen! Çok eğleneceğiz!", "room"),
    ("L", "A8", "bear",    "Olmaz Maşa, evde sıcacık oturmak daha iyi.", "room"),
    ("L", "A9", "huseyin", "Lütfen Koca Ayı! Biz de çok oynamak istiyoruz!", "room"),
    ("L", "A10","kerim",   "Kar! Kar! Dışarı gidelim!", "room"),
    ("L", "A11","bear",    "Peki peki, tamam! Ama önce kalın giyinin, sakın üşümeyin!", "room"),
    ("L", "A12","masha",   "Yaşasın! Hadi çocuklar, montlarımızı giyelim!", "room"),
    ("G", "dress_up", 3.0, "room"),

    ("G", "go_out", 2.8, "yard"),
    ("L", "C1", "masha",   "Hüseyin, Kerim! Kar topu savaşı başlasın! Hazır mısınız?", "yard"),
    ("L", "C2", "huseyin", "Hazırım! Bak şimdi sana atıyorum Maşa!", "yard"),
    ("G", "throw1", 1.8, "yard"),
    ("L", "C3", "masha",   "Ha ha! Kaçırdın! Şimdi sıra bende!", "yard"),
    ("G", "throw2", 1.8, "yard"),
    ("L", "C4", "kerim",   "Kar topu! Alın bakalım! Hı hı hı!", "yard"),
    ("G", "throw3", 1.6, "yard"),
    ("L", "C5", "huseyin", "Ay, tam yüzüme geldi! Bekle Kerim, seni yakalayacağım!", "yard"),
    ("G", "chase", 2.0, "yard"),
    ("L", "C6", "masha",   "Ha ha ha! Çok eğleniyoruz!", "yard"),
    ("L", "C7", "bear",    "Çocuklar dikkatli olun, çok koşup düşmeyin!", "yard"),
    ("G", "hit_bear", 1.9, "yard"),
    ("L", "C8", "bear",    "Hey! Kim attı bunu?", "yard"),
    ("L", "C9", "masha",   "Ben değilim, Hüseyin attı!", "yard"),
    ("L", "C10","huseyin", "Ben mi? Hayır, Kerim attı!", "yard"),
    ("L", "C11","kerim",   "Hı hı hı! Koca Ayı!", "yard"),
    ("L", "C12","bear",    "Tamam tamam, anladım! Durun bakalım, size çok güzel bir sürprizim var!", "yard"),

    ("G", "get_sled", 2.8, "yard"),
    ("L", "D1", "bear",    "İşte kar kızağım! Haydi bakalım, hepiniz atlayın!", "yard"),
    ("L", "D2", "masha",   "Yaşasın! Hüseyin sen öne, Kerim sen ortaya, ben de arkaya!", "yard"),
    ("L", "D3", "huseyin", "Tamam! Kerim, sıkı tutun!", "yard"),
    ("L", "D4", "kerim",   "Hoppa! Hoppa!", "yard"),
    ("L", "D5", "bear",    "Sıkı tutunun, kalkıyoruz!", "yard"),
    ("G", "sled_ride1", 3.2, "forest"),
    ("L", "D6", "masha",   "Daha hızlı Koca Ayı, daha hızlı!", "forest"),
    ("G", "sled_ride2", 2.6, "forest"),
    ("L", "D7", "huseyin", "Vay canına, resmen uçuyoruz!", "forest"),
    ("G", "sled_ride3", 2.6, "forest"),
    ("L", "D8", "bear",    "Hah hah... Biraz yoruldum ama sizin mutluluğunuz için her şeye değer.", "forest"),

    ("G", "walk_home", 2.5, "sunset"),
    ("L", "E1", "masha",   "Ohh, çok yorulduk ama çok güzel bir gündü!", "sunset"),
    ("L", "E2", "huseyin", "Çok üşüdüm, hadi eve girelim!", "sunset"),
    ("L", "E3", "bear",    "Ben de içeride size sıcak çikolata yapayım, haydi!", "sunset"),
    ("L", "E4", "kerim",   "Çikolata! Çikolata!", "sunset"),
    ("G", "porch_wave", 1.8, "sunset"),
    ("L", "E5", "masha",   "Bu günümüz de bitti! Yarın yeni maceralarda görüşürüz!", "sunset"),
    ("G", "end", 5.5, "end"),
]


def synth_line(lid, spk, text):
    raw_mp3 = os.path.join(AUD, f"{lid}_raw.mp3")
    wav = os.path.join(AUD, f"{lid}.wav")
    if not os.path.exists(raw_mp3):
        gTTS(text=text, lang="tr").save(raw_mp3)
    pitch, speed = VOICE_STYLE[spk]
    # asetrate shifts pitch & speed together; atempo restores speed/pitch ratio
    # We want final pitch = pitch, final speed = speed => atempo = speed / pitch
    atempo = speed / pitch
    # Build atempo chain if outside [0.5, 2.0]
    flt = f"asetrate={int(24000*pitch)},aresample={SR},atempo={atempo:.4f},silenceremove=start_periods=1:start_threshold=-42dB:start_silence=0.04,areverse,silenceremove=start_periods=1:start_threshold=-42dB:start_silence=0.04,areverse,loudnorm=I=-16:TP=-2:LRA=7"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", raw_mp3, "-af", flt, "-ar", str(SR), "-ac", "1", wav],
        check=True,
    )
    with wave.open(wav, "rb") as w:
        n = w.getnframes()
        a = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float64) / 32768.0
    return wav, n / SR, a


def envelope(a):
    hop = SR / FPS
    nfr = int(len(a) / hop) + 1
    e = np.array([
        np.sqrt(np.mean(a[int(i * hop):int((i + 1) * hop)] ** 2)) if int(i * hop) < len(a) else 0.0
        for i in range(nfr)
    ])
    ref = np.percentile(e, 92) + 1e-6
    e = np.clip(e / ref, 0.0, 1.0)
    k = np.array([0.25, 0.5, 0.25])
    e = np.convolve(e, k, mode="same")
    return [round(float(x), 3) for x in e]


def note_freq(midi):
    return 440.0 * (2.0 ** ((midi - 69) / 12.0))


def synth_note(freq, dur, kind="bell", vol=0.14):
    n = max(1, int(SR * dur))
    t = np.arange(n) / SR
    if kind == "bell":
        s = np.sin(2 * np.pi * freq * t) * 0.7 + np.sin(2 * np.pi * freq * 2 * t) * 0.25 + np.sin(2 * np.pi * freq * 3 * t) * 0.05
        env = np.minimum(1.0, t / 0.015) * np.exp(-t * 3.8)
    elif kind == "bass":
        s = np.sin(2 * np.pi * freq * t) * 0.8 + np.sin(2 * np.pi * freq * 2 * t) * 0.2
        env = np.minimum(1.0, t / 0.02) * np.exp(-t * 2.2)
    elif kind == "pizz":
        s = np.sin(2 * np.pi * freq * t) * 0.75 + np.sign(np.sin(2 * np.pi * freq * t)) * 0.12
        env = np.minimum(1.0, t / 0.008) * np.exp(-t * 6.0)
    else:
        s = np.sin(2 * np.pi * freq * t)
        env = np.minimum(1.0, t / 0.02) * np.exp(-t * 2.5)
    return s * env * vol


def mix_at(buf, sig, t_sec, pan=0.5):
    idx = int(t_sec * SR)
    if idx < 0 or idx >= len(buf):
        return
    end = min(len(buf), idx + len(sig))
    c = sig[:end - idx]
    buf[idx:end, 0] += c * (1.0 - 0.35 * pan)
    buf[idx:end, 1] += c * (0.65 + 0.35 * pan)


def build_sfx_and_music(events, total_dur):
    N = int((total_dur + 1.0) * SR)
    mix = np.zeros((N, 2), dtype=np.float64)
    rng = np.random.default_rng(123)

    # Playful Russian-cartoon-style pizzicato + glockenspiel winter melody loop
    # 4/4 bouncy motif in C major / A minor
    beat = 0.42
    bars_melody = [
        # Bar 1-2 (C - G)
        [72, 76, 79, 76, 74, 77, 74, 71],
        [72, 76, 79, 84, 83, 79, 76, 74],
        # Bar 3-4 (F - G - C)
        [77, 81, 84, 81, 79, 76, 74, 72],
        [74, 77, 79, 83, 84, 79, 76, 72],
    ]
    bars_bass = [
        [48, 55, 48, 55],
        [48, 55, 43, 55],
        [41, 48, 48, 52],
        [43, 55, 48, 48],
    ]
    t = 0.2
    bar_idx = 0
    while t < total_dur - 1.5:
        mel = bars_melody[bar_idx % len(bars_melody)]
        bas = bars_bass[bar_idx % len(bars_bass)]
        # Determine scene energy: louder in gaps/sled/snowball, softer during speech
        for step, m in enumerate(mel):
            tt = t + step * (beat * 0.5)
            if tt >= total_dur - 1.0:
                break
            mix_at(mix, synth_note(note_freq(m), 0.38, "bell", 0.065), tt, pan=0.45)
        for step, b in enumerate(bas):
            tt = t + step * beat
            if tt >= total_dur - 1.0:
                break
            mix_at(mix, synth_note(note_freq(b), 0.42, "bass", 0.075), tt, pan=0.5)
            mix_at(mix, synth_note(note_freq(b + 12), 0.22, "pizz", 0.045), tt + beat * 0.5, pan=0.55)
        t += beat * 4
        bar_idx += 1

    # Add sound effects aligned to events
    def add_whoosh_splat(t_whoosh, t_splat):
        # Whoosh
        nw = int(SR * 0.28)
        tw = np.arange(nw) / SR
        w_sig = np.convolve(rng.normal(0, 1, nw), np.ones(12) / 12, mode="same") * np.sin(np.pi * tw / 0.28) * 0.16
        mix_at(mix, w_sig, t_whoosh, pan=0.4)
        # Snow splat
        ns = int(SR * 0.22)
        ts = np.arange(ns) / SR
        sp = rng.normal(0, 1, ns) * np.exp(-ts * 18) * 0.24 + np.sin(2 * np.pi * np.linspace(190, 70, ns) * ts) * np.exp(-ts * 16) * 0.18
        mix_at(mix, sp, t_splat, pan=0.6)

    def add_sleigh_bells(t0, t1):
        tt = t0
        while tt < t1 - 0.3:
            for f in (2800, 3450, 4120):
                mix_at(mix, synth_note(f + rng.uniform(-60, 60), 0.18, "bell", 0.025), tt, pan=float(rng.uniform(0.3, 0.7)))
            tt += 0.36

    ev_map = {e["id"]: e for e in events}
    for gid, w_off, s_off in [("throw1", 0.2, 0.85), ("throw2", 0.2, 0.85), ("throw3", 0.15, 0.75), ("hit_bear", 0.2, 0.9)]:
        if gid in ev_map:
            add_whoosh_splat(ev_map[gid]["start"] + w_off, ev_map[gid]["start"] + s_off)

    if "sled_ride1" in ev_map and "D8" in ev_map:
        add_sleigh_bells(ev_map["sled_ride1"]["start"], ev_map["D8"]["start"])

    # Sparkle chime on dress_up
    if "dress_up" in ev_map:
        ts = ev_map["dress_up"]["start"] + 0.6
        for i, m in enumerate([72, 76, 79, 84, 88]):
            mix_at(mix, synth_note(note_freq(m), 0.45, "bell", 0.11), ts + i * 0.11, pan=0.5)

    # Gentle music ducking during speech & mix in voices
    duck = np.ones(N, dtype=np.float64)
    for e in events:
        if e["type"] == "line":
            i0 = max(0, int((e["start"] - 0.12) * SR))
            i1 = min(N, int((e["end"] + 0.15) * SR))
            duck[i0:i1] = 0.28
    # Smooth ducking envelope
    duck = np.convolve(duck, np.ones(int(SR * 0.18)) / int(SR * 0.18), mode="same")
    mix[:, 0] *= duck
    mix[:, 1] *= duck

    for e in events:
        if e["type"] == "line":
            with wave.open(e["wav"], "rb") as w:
                a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float64) / 32768.0
            mix_at(mix, a * 0.85, e["start"], pan=0.5)

    # Fade in & out
    fi = int(SR * 0.8)
    fo = int(SR * 2.0)
    mix[:fi] *= np.linspace(0, 1, fi)[:, None]
    mix[N - fo:] *= np.linspace(1, 0, fo)[:, None]

    peak = np.max(np.abs(mix))
    if peak > 0.92:
        mix = mix / peak * 0.92

    out_wav = os.path.join(ROOT, "master_audio.wav")
    pcm = (np.clip(mix, -1, 1) * 32767).astype(np.int16)
    with wave.open(out_wav, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())
    return out_wav


def main():
    t = 0.0
    events = []
    for item in SCRIPT:
        if item[0] == "G":
            _, gid, dur, sec = item
            events.append({"type": "gap", "id": gid, "sec": sec, "start": round(t, 3), "end": round(t + dur, 3)})
            t += dur
        else:
            _, lid, spk, text, sec = item
            wav, dur, a = synth_line(lid, spk, text)
            events.append({
                "type": "line", "id": lid, "spk": spk, "text": text, "sec": sec,
                "start": round(t, 3), "end": round(t + dur, 3),
                "wav": wav, "env": envelope(a),
            })
            t += dur + PAUSE

    master = build_sfx_and_music(events, t)
    tl_path = os.path.join(ROOT, "timeline.json")
    with open(tl_path, "w", encoding="utf-8") as f:
        json.dump({"total": round(t, 3), "audio": master, "events": events}, f, ensure_ascii=False)
    print(f"Master audio ready: {master} | Total duration: {t:.1f}s ({t/60:.2f} min)")


if __name__ == "__main__":
    main()
