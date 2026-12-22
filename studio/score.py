"""Original stereo scores and scene accents. No downloaded samples or loops."""
import hashlib
import json
import math
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import ndimage, signal

from .base import SR, require, write

# BPM, tonic (MIDI), chord order, pluck pattern (eighth-note offset, voice).
# The last bar resolves at the tonic, whatever the actual narration duration.
ARRANGEMENTS = {
    "nature":   (91, 50, "16425145", [(0, 2), (1.5, 4), (3, 3), (6, 1)]),
    "history":  (76, 48, "64256345", [(0, 1), (3, 3), (6, 2)]),
    "industry": (107, 51, "12643645", [(0, 1), (2, 3), (3, 2), (5, 3), (7, 4)]),
    "sports":   (123, 50, "61451645", [(0, 3), (1, 2), (3, 4), (4, 2), (6, 3)]),
    "culture":  (97, 53, "41562451", [(0, 2), (2, 4), (3.5, 3), (5, 2), (7, 1)]),
}
VOICINGS = {
    "1": (-12, 0, 7, 14, 16), "2": (-10, 2, 9, 12, 17),
    "3": (-8, 4, 7, 14, 19), "4": (-5, 2, 7, 12, 16),
    "5": (-3, 4, 9, 11, 14), "6": (-15, 0, 9, 14, 16),
}


def _rms(x):
    return max(1e-9, math.sqrt(np.mean(x*x, dtype=np.float64)))


def _gain(db):
    return 10**(db/20)


def _band(x, lo, hi):
    sos = signal.butter(2, (lo, hi), fs=SR, btype="band", output="sos")
    return signal.sosfilt(sos, x, axis=0).astype(np.float32)


def _time(seconds):
    return np.arange(round(seconds*SR), dtype=np.float32)/SR


def _put(track, when, x, level, pan=0):
    first = round(when*SR)
    a, b = max(0, -first), min(len(x), len(track)-first)
    if b <= a:
        return
    for ch, p in enumerate((-pan, pan)):
        track[first+a:first+b, ch] += x[a:b]*(level*math.sqrt(1+p))


def _pluck(f, rng, bright):
    # String partials ring for different lengths. A short filtered pick attack
    # and a very slight initial pitch bend keep the onset distinct from a bell.
    t = _time(1.65)
    phase = 2*np.pi*f*(t + .00022*(1-np.exp(-t*72)))
    x = np.zeros_like(t)
    for h, amp in enumerate((1, .47, .29, .09, .15, .042), 1):
        x += amp*bright**(h-1)*np.sin(phase*h*(1+.00009*h*h))*np.exp(-(3.5+1.4*h)*t)
    n = SR//20
    x[:n] += .26*_band(rng.standard_normal(n), 660, 4300)*np.exp(-t[:n]*155)
    return x*(1-np.exp(-t*440))


def _bow(f, dur, rng):
    t = _time(dur)
    phase = 2*np.pi*(f*t + .038*np.sin(2*np.pi*rng.uniform(3.6, 5.1)*t) + rng.random())
    x = np.sin(phase)+.39*np.sin(2*phase)+.18*np.sin(3*phase)+.08*np.sin(5*phase)
    return x*np.sin(np.pi*np.clip(t/.53, 0, 1)/2)**2*np.clip((dur-t)/.78, 0, 1)**2


def _drum(f, strength):
    t = _time(.8)
    phase = 2*np.pi*f*(t+.032*strength*(1-np.exp(-55*t)))
    return (np.sin(phase)+.33*np.sin(phase*2)+.16*np.sin(phase*3)) * (
        (1-np.exp(-750*t))*np.exp(-10*t))


def _compose(n, style, rng):
    bpm, tonic, progression, pattern = ARRANGEMENTS[style]
    bars = max(2, round(n/SR*bpm/240))
    bar = n/SR/bars
    fast = style in ("sports", "industry")
    history = style == "history"
    track = np.zeros((n, 2), np.float32)
    for i in range(bars):
        last = i == bars-1
        chord = "1" if last else "5" if i == bars-2 else progression[i % len(progression)]
        hz = [440*2**((tonic+s-69)/12) for s in VOICINGS[chord]]
        start = bar*i
        # Give the middle reveal a half-bar of space, then broaden the harmony.
        space = i == bars//2
        for k, f in enumerate(hz):
            if k == 4 and i < bars//2:
                continue
            level = (.29, .17, .14, .105, .068)[k]
            for direction in (-1, 1):
                x = _bow(f*(1+direction*.0023), bar+.56, rng)
                _put(track, start, x, level*.67, direction*(.07 if k == 0 else .64))
        for j, (offset, k) in enumerate(pattern):
            if (space and offset < 4) or (last and j > 1) or (j >= 2 and i % 3 == 0):
                continue
            when = start+offset*bar/8+rng.uniform(.002, .018)
            f = hz[k]*(2 if j == 0 and i % 4 == 2 else 1)
            x = _pluck(f, rng, 1.04 if fast else .91)
            _put(track, when, x, (.46 if j else .62)*rng.uniform(.87, 1), (-.34, .40, .22, -.25, .31)[j])
            _put(track, when+bar*1.5/8, x, .096, -.47 if j % 2 else .46)
        if space or last:
            continue
        for off in ((0, 3, 4, 6) if fast else (0, 5) if not history else (0,)):
            _put(track, start+bar*off/8, _drum(hz[0]*.81, 1.8 if fast else 1), .85 if not off else .39)
        if i and not history:
            for off in ((1, 2, 3, 5, 6, 7) if fast else (2, 6)):
                t = _time(.18)
                x = _band(rng.standard_normal(len(t)), 3100, 8000)*np.exp(-t*35)
                _put(track, start+bar*off/8+.011, x, .15 if fast else .087, rng.uniform(-.58,.58))
    # Decorrelated, smoothly decaying room reflections keep the voice centred.
    t = _time(1.1)
    for ch in (0, 1):
        ir = _band(rng.standard_normal(len(t)), 170, 4400)*np.exp(-6*t)*(t>.026)
        ir *= .26/np.linalg.norm(ir)
        track[:, ch] += signal.oaconvolve(track[:, ch], ir)[:n]
    track -= .45*_band(track, 1050, 4200)
    track *= _gain(-29 if fast else -29.8)/_rms(track)
    if style == "nature":
        t = _time(n/SR)
        for ch in (0, 1):
            water = _band(rng.standard_normal(n), 290, 2400)
            swell = .48+.49*np.sin(2*np.pi*t/5.6+ch*.21+.4*np.sin(1.5*t))
            track[:, ch] += _gain(-42)*water/_rms(water)*swell
    return track, round(240/bar, 2)


def _accents(track, scenes, rng):
    count = 0
    for i, scene in enumerate(scenes):
        fx = scene.get("fx")
        if not fx:
            continue
        when = scene["start"]
        if fx == "ping":
            t = _time(.72)
            phase = 2*np.pi*880*(t-.0025*(1-np.exp(-t*180)))
            x = (np.sin(phase)+.22*np.sin(phase*2.02))*np.exp(-t*9)
            level = -37
        elif fx == "hit":
            x, level = _drum(74, 2.4), -32
        else:
            duration, lead, lo, hi, level = {
                "wave": (1.45, .33, 220, 2600, -36),
                "sweep": (.43, .23, 380, 3300, -34),
                "rise": (.91, .81, 140, 1900, -34),
            }[fx]
            when = max(0, when-lead)
            t = _time(duration)
            p = t/duration
            x = _band(rng.standard_normal(len(t)), lo, hi)
            x *= (p**2*np.clip((1-p)*8, 0, 1) if fx == "rise" else np.sin(np.pi*p)**2)
        x *= np.clip(np.arange(len(x))/200, 0, 1)
        _put(track, when, x, _gain(level)/_rms(x), (.28 if i % 2 else -.28))
        count += 1
    return count


def _duck(voice):
    # Speech energy in 10 ms blocks, 60 ms lookahead and a smooth release.
    hop = SR//100
    frames = np.pad(voice, (0, (-len(voice)) % hop)).reshape(-1, hop)
    rms = np.sqrt(np.mean(frames**2, axis=1)+1e-10)
    activity = np.clip((20*np.log10(rms)+44)/19, 0, 1)
    peak = ndimage.maximum_filter1d(activity, 15, origin=1)
    envelope = ndimage.gaussian_filter1d(peak, 4.2)
    for i in range(1, len(envelope)):
        envelope[i] = max(envelope[i], envelope[i-1]*.968)
    gain = _gain(-5.5*envelope)
    return np.interp(np.arange(len(voice)), np.arange(len(gain))*hop, gain).astype(np.float32)


def _normalize(raw):
    """Measure, apply EBU R128 gain with true-peak control, then verify PCM."""
    target = "loudnorm=I=-15:TP=-2:LRA=7:print_format=json"
    def ffmpeg(samples, filt, render=False):
        args = ["ffmpeg", "-hide_banner", "-nostats", "-f", "f32le", "-ar", str(SR),
                "-ac", "2", "-i", "pipe:0", "-af", filt]
        args += ["-ar", str(SR), "-f", "f32le", "pipe:1"] if render else ["-f", "null", "-"]
        r = subprocess.run(args, input=samples.tobytes(), capture_output=True, check=True)
        log = r.stderr.decode(errors="replace")
        return json.loads(log[log.rindex("{"):log.rindex("}")+1]), r.stdout
    m, _ = ffmpeg(raw, target)
    fitted = (target + f":measured_I={m['input_i']}:measured_LRA={m['input_lra']}"
              f":measured_TP={m['input_tp']}:measured_thresh={m['input_thresh']}"
              f":offset={m['target_offset']}:linear=true,aresample={SR},apad,atrim=end_sample={len(raw)}")
    second, pcm = ffmpeg(raw, fitted, True)
    out = np.frombuffer(pcm, dtype="<f4").reshape(-1, 2)
    require(out.shape == raw.shape and np.isfinite(out).all(), "Invalid normalized audio")
    result, _ = ffmpeg(out, target)
    return out, {"input_lufs": float(m["input_i"]), "mode": second["normalization_type"],
                 "lufs": float(result["input_i"]), "true_peak_dbtp": float(result["input_tp"]),
                 "lra_lu": float(result["input_lra"])}


def mix(folder: Path, scenes: list[dict], style: str) -> None:
    voice, sr = sf.read(folder/"voice.wav", dtype="float32")
    require(sr == SR and voice.ndim == 1 and np.isfinite(voice).all() and _rms(voice) > .001,
            "Expected audible 48 kHz mono voice.wav")
    n = len(voice)
    seed = hashlib.sha256("".join(s["text"] for s in scenes).encode()).digest()
    rng = np.random.default_rng(int.from_bytes(seed[:8], "big"))
    track, bpm = _compose(n, style, rng)
    gain = _duck(voice)
    track *= gain[:, None]
    count = _accents(track, scenes, rng)
    t = _time(n/SR)
    track *= (np.minimum(1, t/.035)*np.clip((n/SR-t)/.85, 0, 1)**1.4)[:, None]
    margin = round(20*math.log10(_rms(voice)/_rms(track)), 2)
    raw = track + voice[:, None]
    # Rounded knee to catch isolated speech peaks before the two-pass analysis.
    raw = np.clip(raw, -.45, .45) + .21*np.tanh((raw-np.clip(raw, -.45, .45))/.21)
    out, report = _normalize(raw)
    report.update(style=style, bpm=bpm, fx_count=count, samples=n, sample_rate=SR,
                  channels=2, voice_to_background_db=margin,
                  max_duck_db=round(-20*math.log10(gain.min()), 2))
    write(folder/"audio.json", report)
    require(abs(report["lufs"]+15) <= .7 and report["true_peak_dbtp"] <= -1.75 and margin >= 10,
            f"Check final mix levels: {report}")
    sf.write(folder/"mix.wav", out, SR, subtype="PCM_24")
