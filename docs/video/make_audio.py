"""Voice-over + original background music for the explainer video.

Step 1  python make_audio.py voice   -> voice/s1..s10.wav + timings.js (scene lengths fitted to the narration)
Step 2  python make_audio.py music   -> music.wav (original tune, made here with numpy; no licence issues)
Step 3  python make_audio.py mix     -> soundtrack.wav (voice + music, music ducks under the voice)
"""
import asyncio
import json
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
VOICE_DIR = HERE / "voice"
SR = 48000
VOICE = "en-US-EmmaNeural"
RATE = "+4%"

# one narration line per scene (same order as SCENES in explainer.html)
LINES = [
    "Meet Hard Hat Heroes: an A.I. that keeps an eye on safety gear at construction sites, in real time.",
    "On a real site, one safety officer has to watch lots of cameras. If someone takes off their helmet for a few seconds... nobody sees it.",
    "So we built a system that watches every camera. We took pre-trained detectors, YOLO eleven and R T Detter, and fine-tuned them to spot people, helmets, vests, and who is missing them.",
    "Every frame rides a conveyor belt. Detect the gear. Match each helmet to its owner. Track every worker with an I.D. Smooth the results over fifteen frames. Check the danger zones. And finally... raise the alert!",
    "But whose helmet is it? A helmet only counts when it sits on the head. Holding it in your hand? Nope, that doesn't count.",
    "Then comes the three-second rule. If a worker stays in a danger zone without their gear for three seconds, we send one alert. Not a hundred.",
    "We raced two models. R T Detter is a little more accurate, but YOLO is about seven times faster, so YOLO runs the live demo. We even caught a data leak in the dataset, and re-tested on clean photos for honest numbers.",
    "And here it is on a real construction video! About nine frames per second on a normal laptop, with no G.P.U. Every worker gets an I.D., and faces are blurred for privacy.",
    "Best part? Anyone can use it. Pick a video, draw the danger zones, press Run, and get alerts with snapshots.",
    "A big thank you to Ma'am Nabia Khalid for guiding us. From Ali and Hassam... shift over!",
]
# minimum scene lengths (the animations were designed for these) and lead-in before the voice starts
MIN_LEN = [6, 6, 8, 12, 8, 7, 8, 9, 6, 6]
LEAD = 0.6
TAIL = 0.9


def ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def to_wav(src, dst):
    subprocess.run([ffmpeg(), "-loglevel", "error", "-y", "-i", str(src), "-ac", "1", "-ar", str(SR), str(dst)], check=True)


def read_wav(p):
    with wave.open(str(p)) as w:
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
        if w.getnchannels() == 2:
            a = a.reshape(-1, 2).mean(1)
    return a


def write_wav(p, x):
    x = np.clip(x, -1, 1)
    if x.ndim == 1:
        x = np.stack([x, x], 1)
    with wave.open(str(p), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((x * 32767).astype(np.int16).tobytes())


async def tts_all():
    import edge_tts
    VOICE_DIR.mkdir(exist_ok=True)
    for i, line in enumerate(LINES, 1):
        mp3 = VOICE_DIR / f"s{i}.mp3"
        await edge_tts.Communicate(line, VOICE, rate=RATE).save(str(mp3))
        to_wav(mp3, VOICE_DIR / f"s{i}.wav")


def voice():
    asyncio.run(tts_all())
    lens, info = [], []
    for i in range(1, len(LINES) + 1):
        d = len(read_wav(VOICE_DIR / f"s{i}.wav")) / SR
        L = round(max(MIN_LEN[i - 1], LEAD + d + TAIL), 2)
        lens.append(L)
        info.append({"scene": i, "voice_s": round(d, 2), "scene_s": L})
    (HERE / "timings.js").write_text(
        "// written by make_audio.py: scene lengths fitted to the voice-over\n"
        f"window.LENS = {json.dumps(lens)};\nwindow.VOICE_LEAD = {LEAD};\n", encoding="utf-8")
    (VOICE_DIR / "timings.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    for r in info:
        print(r)
    print("total", round(sum(lens), 2), "s")


# ---------------- music: original bouncy tune, C major, I-V-vi-IV ----------------
def note_hz(n):  # MIDI note -> Hz
    return 440 * 2 ** ((n - 69) / 12)


def pluck(f, dur, amp=1.0, bright=1.0):
    t = np.arange(int(dur * SR)) / SR
    env = np.exp(-t * 7.0) * np.minimum(1, t / 0.004)
    x = (np.sin(2 * np.pi * f * t) + 0.35 * bright * np.sin(2 * np.pi * 2 * f * t) * np.exp(-t * 10)
         + 0.18 * bright * np.sin(2 * np.pi * 4.01 * f * t) * np.exp(-t * 18))
    return amp * env * x


def bass(f, dur, amp=1.0):
    t = np.arange(int(dur * SR)) / SR
    env = np.minimum(1, t / 0.01) * np.exp(-t * 3.0)
    return amp * env * (np.sin(2 * np.pi * f * t) + 0.25 * np.sin(2 * np.pi * 2 * f * t))


def kick(amp=1.0):
    t = np.arange(int(0.25 * SR)) / SR
    f = 50 + 90 * np.exp(-t * 30)
    return amp * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 14)


def shaker(amp=1.0, rng=np.random.default_rng(7)):
    t = np.arange(int(0.07 * SR)) / SR
    n = rng.standard_normal(len(t))
    n = np.diff(n, prepend=0)  # crude high-pass
    return amp * n * np.exp(-t * 60)


def add(buf, x, at):
    i = int(at * SR)
    if i >= len(buf):
        return
    j = min(len(buf), i + len(x))
    buf[i:j] += x[: j - i]


def music(total):
    bpm = 112
    beat = 60 / bpm
    bar = 4 * beat
    out = np.zeros(int((total + 2) * SR))
    chords = [[60, 64, 67], [55, 59, 62], [57, 60, 64], [53, 57, 60]]  # C G Am F
    roots = [36, 43, 45, 41]
    # a little melody per chord (scale degrees in C major pentatonic-ish), 8 eighth-notes per bar
    mel = [[72, 0, 76, 79, 0, 76, 74, 0], [74, 0, 71, 74, 79, 0, 74, 0],
           [72, 0, 76, 0, 81, 79, 76, 0], [77, 0, 76, 72, 0, 74, 0, 0]]
    mel_b = [[79, 0, 76, 0, 72, 74, 76, 0], [74, 76, 74, 0, 71, 0, 67, 0],
             [76, 0, 72, 76, 0, 81, 0, 79], [77, 76, 74, 0, 72, 0, 0, 0]]
    nbars = int(total / bar) + 1
    for b in range(nbars):
        t0 = b * bar
        k = b % 4
        section = (b // 4) % 4
        intro = b < 2
        # chord stabs on the off-beats (ukulele-ish)
        for s in range(4):
            for n in chords[k]:
                add(out, pluck(note_hz(n), 0.35, 0.10, 0.6), t0 + s * beat + beat / 2)
        # bass on 1 and 3
        add(out, bass(note_hz(roots[k]), beat * 1.8, 0.35), t0)
        add(out, bass(note_hz(roots[k] + 7), beat * 1.8, 0.25), t0 + 2 * beat)
        if not intro:
            for s in range(4):
                add(out, kick(0.45 if s % 2 == 0 else 0.25), t0 + s * beat)
            for e in range(8):
                add(out, shaker(0.05 if e % 2 else 0.03), t0 + e * beat / 2)
        # melody (marimba-ish), alternating phrases; quieter in some sections for variety
        line = (mel if section % 2 == 0 else mel_b)[k]
        if not intro:
            for e, n in enumerate(line):
                if n:
                    add(out, pluck(note_hz(n), 0.5, 0.16, 1.0), t0 + e * beat / 2)
    # gentle reverb-ish smear
    d = int(0.11 * SR)
    wet = np.zeros_like(out)
    wet[d:] += out[:-d] * 0.25
    wet[2 * d:] += out[:-2 * d] * 0.12
    out = out + wet
    out = out[: int(total * SR)]
    # fade in / out
    fi, fo = int(0.8 * SR), int(3.0 * SR)
    out[:fi] *= np.linspace(0, 1, fi)
    out[-fo:] *= np.linspace(1, 0, fo)
    out /= np.max(np.abs(out)) + 1e-9
    return out * 0.9


# ---------------- music v2: calm modern "tech showcase" (default) ----------------
def music_tech(total):
    from scipy.signal import butter, lfilter
    rng = np.random.default_rng(11)
    bpm = 92
    beat = 60 / bpm
    bar = 4 * beat
    n = int((total + 3) * SR)
    pad = np.zeros(n); keys = np.zeros(n); arp = np.zeros(n); drums = np.zeros(n); sub = np.zeros(n)
    # Fmaj7 - G6 - Em7 - Am7 (warm, slightly hopeful, not childish)
    chords = [[53, 57, 60, 64], [55, 59, 62, 64], [52, 55, 59, 62], [57, 60, 64, 67]]
    roots = [41, 43, 40, 45]

    def tt(d):
        return np.arange(int(d * SR)) / SR

    def pad_note(f, d):
        t = tt(d)
        x = np.zeros_like(t)
        for det in (-0.12, 0.0, 0.11):  # 3 detuned voices, soft saw (6 harmonics)
            ff = f * 2 ** (det / 12)
            for h in range(1, 7):
                x += np.sin(2 * np.pi * ff * h * t + h * det * 7) / h
        env = np.minimum(1, t / 0.9) * np.minimum(1, (d - t) / 0.8)
        return x * env / 9

    def ep_note(f, d, v):  # electric-piano-like FM tone
        t = tt(d)
        idx = 1.6 * np.exp(-t * 4)
        x = np.sin(2 * np.pi * f * t + idx * np.sin(2 * np.pi * f * t))
        x += 0.15 * np.sin(2 * np.pi * 14 * f * t) * np.exp(-t * 30)  # tine click
        return v * x * np.exp(-t * 1.6) * np.minimum(1, t / 0.005)

    def soft_pluck(f, d, v):
        t = tt(d)
        return v * np.sin(2 * np.pi * f * t) * (1 + 0.3 * np.sin(2 * np.pi * 2 * f * t)) * np.exp(-t * 9) * np.minimum(1, t / 0.003)

    def kick2(v):
        t = tt(0.35)
        f = 45 + 70 * np.exp(-t * 25)
        return v * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9)

    def snap(v):  # soft clap/snare
        t = tt(0.25)
        nz = rng.standard_normal(len(t))
        b, a = butter(2, [900 / (SR / 2), 5000 / (SR / 2)], btype="band")
        nz = lfilter(b, a, nz)
        return v * (nz * np.exp(-t * 22) + 0.3 * np.sin(2 * np.pi * 190 * t) * np.exp(-t * 30))

    def hat(v):
        t = tt(0.06)
        nz = rng.standard_normal(len(t))
        b, a = butter(2, 7000 / (SR / 2), btype="high")
        return v * lfilter(b, a, nz) * np.exp(-t * 70)

    nbars = int(total / bar) + 2
    for b_ in range(nbars):
        t0 = b_ * bar
        k = b_ % 4
        ch = chords[k]
        intro = b_ < 2
        outro = t0 > total - 2 * bar
        for m in ch:
            add(pad, pad_note(note_hz(m), bar + 0.9), t0)
        # electric piano: chord on 1, lighter re-hit on the "and" of 2
        for m in ch:
            add(keys, ep_note(note_hz(m + 12), 2.2, 0.20), t0)
            add(keys, ep_note(note_hz(m + 12), 1.4, 0.10), t0 + 1.5 * beat)
        # sub bass: root on 1, pickup on the "and" of 3
        add(sub, bass_tone(note_hz(roots[k]), bar * 0.7, 0.5), t0)
        add(sub, bass_tone(note_hz(roots[k]), beat * 0.9, 0.35), t0 + 2.5 * beat)
        # arpeggio (8ths, chord tones up an octave), from bar 3
        if not intro:
            pattern = [0, 2, 1, 3, 2, 1, 3, 2]
            for e, p in enumerate(pattern):
                add(arp, soft_pluck(note_hz(ch[p] + 12), 0.4, 0.07 + 0.02 * (e % 2 == 0)), t0 + e * beat / 2)
        # drums: from bar 3, out for the last 2 bars
        if not intro and not outro:
            add(drums, kick2(0.55), t0)
            add(drums, kick2(0.40), t0 + 2.5 * beat)
            add(drums, snap(0.16), t0 + beat)
            add(drums, snap(0.16), t0 + 3 * beat)
            for e in range(8):
                add(drums, hat(0.05 if e % 2 else 0.028), t0 + e * beat / 2 + (0.012 if e % 2 else 0))
    # tone shaping
    b, a = butter(2, 1500 / (SR / 2)); pad = lfilter(b, a, pad)
    b, a = butter(2, 3500 / (SR / 2)); arp = lfilter(b, a, arp)
    b, a = butter(2, 160 / (SR / 2)); sub = lfilter(b, a, sub)
    # dotted-8th echo on the arp, small room on keys/pad
    d = int(0.75 * beat * SR)
    echo = np.zeros_like(arp); echo[d:] += arp[:-d] * 0.35; echo[2 * d:] += arp[:-2 * d] * 0.15
    arp = arp + echo
    room = np.zeros_like(keys)
    for dl, g in ((0.043, 0.25), (0.071, 0.2), (0.113, 0.15), (0.17, 0.1)):
        k_ = int(dl * SR); room[k_:] += (keys + pad * 0.5)[:-k_] * g
    out = pad * 0.55 + keys * 0.8 + room * 0.6 + arp * 0.9 + drums * 0.9 + sub * 0.9
    out = out[: int(total * SR)]
    fi, fo = int(1.5 * SR), int(3.5 * SR)
    out[:fi] *= np.linspace(0, 1, fi)
    out[-fo:] *= np.linspace(1, 0, fo)
    out = np.tanh(out / (np.max(np.abs(out)) + 1e-9) * 1.4)  # gentle glue
    out /= np.max(np.abs(out)) + 1e-9
    return out * 0.9


def bass_tone(f, d, v):
    t = np.arange(int(d * SR)) / SR
    env = np.minimum(1, t / 0.015) * np.minimum(1, (d - t) / 0.05) * np.exp(-t * 0.8)
    return v * env * (np.sin(2 * np.pi * f * t) + 0.2 * np.sin(2 * np.pi * 2 * f * t))


def scene_starts():
    lens = json.loads((HERE / "timings.js").read_text(encoding="utf-8").split("window.LENS = ")[1].split(";")[0])
    starts = np.concatenate([[0], np.cumsum(lens)[:-1]])
    return lens, starts


def do_music():
    lens, _ = scene_starts()
    style = sys.argv[2] if len(sys.argv) > 2 else "tech"  # "tech" (default) or "playful" (the first tune)
    write_wav(HERE / "music.wav", music_tech(sum(lens)) if style == "tech" else music(sum(lens)))
    print("music.wav", round(sum(lens), 1), "s")


def mix():
    lens, starts = scene_starts()
    total = sum(lens)
    n = int(total * SR)
    v = np.zeros(n)
    for i, s in enumerate(starts, 1):
        add(v, read_wav(VOICE_DIR / f"s{i}.wav"), s + LEAD)
    m = read_wav(HERE / "music.wav")[:n]
    m = np.pad(m, (0, n - len(m)))
    # ducking: music at 0.25 under the voice, 0.60 in gaps, smoothed
    def movavg(x, w):  # fast moving average (cumulative sum), same length as x
        c = np.cumsum(np.concatenate([np.zeros(w // 2 + 1), x, np.zeros(w)]))
        return (c[w:w + len(x)] - c[:len(x)]) / w

    env = movavg(np.abs(v), int(0.25 * SR))
    talking = (env > 0.01).astype(float)
    talking = movavg(talking, int(0.35 * SR))
    gain = 0.60 - 0.35 * talking
    vn = v / (np.max(np.abs(v)) + 1e-9) * 0.95
    out = vn + m * gain * 0.40
    out /= max(1.0, np.max(np.abs(out)) / 0.97)
    write_wav(HERE / "soundtrack.wav", out)
    print("soundtrack.wav", round(total, 1), "s")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "all"
    if cmd in ("voice", "all"):
        voice()
    if cmd in ("music", "all"):
        do_music()
    if cmd in ("mix", "all"):
        mix()
