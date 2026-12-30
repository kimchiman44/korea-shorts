"""Prepare an existing, time-aligned Typecast take for the Shorts renderer."""
import math
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal

from .base import FPS, SR, require, write
from .voice import stamp


FRAME = SR // FPS
HOP = SR // 50  # same 20 ms activity test as the encoded-film audit


def _rms(x):
    blocks = np.pad(x, (0, -len(x) % HOP)).reshape(-1, HOP)
    return np.sqrt(np.mean(blocks ** 2, axis=1))


def _shorten_pauses(samples, cues):
    """Shorten only quiet room tone wholly between separate speech cues."""
    energy = _rms(samples)
    speech = energy[energy >= .005]
    if not speech.size:
        return samples, cues
    quiet = energy < min(.0036, np.sqrt(np.mean(speech ** 2)) * .032)
    # Preserve at least 120 ms on each side of each quiet interval, including
    # the short crossfade. Working backwards leaves earlier indices unchanged.
    fade = np.linspace(0., 1., HOP // 2)
    minimum = round(max(25., len(cues) * 1.5) * SR)
    for i in range(len(cues) - 1, 0, -1):
        end, begin = cues[i - 1, 1], cues[i, 0]
        if begin - end < .68:
            continue
        first, last = math.ceil(end * SR / HOP), math.floor(begin * SR / HOP)
        edges = np.flatnonzero(np.diff(np.r_[False, quiet[first:last], False])).reshape(-1, 2)
        if not len(edges):
            continue
        a, b = max(edges, key=lambda pair: pair[1] - pair[0])
        remove = min(round((begin - end - .52) * SR), (b - a - 12) * HOP - len(fade),
                     len(samples) - minimum)
        if remove < 2 * HOP:
            continue
        pos = int((2 * first + a + b) * HOP - remove - len(fade)) // 2
        blend = ((1 - fade) * samples[pos:pos + len(fade)]
                 + fade * samples[pos + remove:pos + remove + len(fade)])
        samples = np.concatenate((samples[:pos], blend, samples[pos + remove + len(fade):]))
        cues[i:] -= remove / SR
    return samples, cues


def _fit(samples, cues):
    """Change tempo only near the duration limits, without changing pitch."""
    low, high = max(25, 1.5 * len(cues)), min(60, 3 * len(cues))
    seconds = len(samples) / SR
    speed = 1.
    if not low <= seconds <= high:
        require(low < high, "Scene count incompatible with delivery duration")
        target = min(high - .15, max(low + .15, seconds))
        rate = seconds / target
        require(.92 <= rate <= 1.18, "Review duration before retiming")
        # atempo acts once on the full reading. No word-level splices or repitching.
        raw = subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-f", "f32le", "-ac", "1", "-ar",
            str(SR), "-i", "pipe:0", "-af", f"atempo={rate:.8f}", "-f", "f32le", "pipe:1"
        ], input=samples.astype("<f4").tobytes(), capture_output=True, check=True).stdout
        samples = np.frombuffer(raw, dtype="<f4").astype(float)
        require(abs(len(samples) / SR - target) < .12, "Unexpected retiming drift")
        speed = seconds * SR / len(samples)
        cues = cues / speed
    frames = math.ceil(len(samples) / FRAME)
    require(low <= frames / FPS <= high, "Review duration")
    return np.pad(samples, (0, frames * FRAME - len(samples))), cues, speed


def _level(samples):
    energy = _rms(samples)
    active = energy > max(.0015, energy.max() * .022)
    require(active.any(), "Missing narration")
    samples *= .112 / np.sqrt(np.mean(energy[active] ** 2))
    # Soft knee only for isolated peaks. Keep the rest of the reading linear.
    high = np.abs(samples) > .78
    samples[high] = np.sign(samples[high]) * (
        .78 + .16 * np.tanh((np.abs(samples[high]) - .78) / .16))
    return _rms(samples) >= 10 ** (-45 / 20)


def sync(ep, folder, wav_path, timings):
    """Emit a continuous mono master, matching SRT, script and scene records.

    Supply the timings of each spoken beat in seconds, from the same take and
    script. Use a fresh staging directory, separate from the paid recording.
    """
    folder, wav_path = Path(folder), Path(wav_path)
    beats = ep["beats"]
    cues = np.asarray(timings, dtype=float)
    require(beats and cues.shape == (len(beats), 2) and np.isfinite(cues).all(),
            "Expected one timing per beat")
    require(all(cap.strip() and spoken.strip() for cap, spoken, *_ in beats), "Empty beat")
    require(cues[0, 0] >= 0 and np.all(cues[:, 1] > cues[:, 0]) and
            np.all(cues[1:, 0] >= cues[:-1, 1] - .002), "Invalid cue order")
    require(not any((folder / name).exists() or (folder / name).is_symlink()
                    for name in ("voice.wav", "captions.srt", "script.txt")),
            "Use an empty narration staging area")
    info = sf.info(wav_path)
    require(info.format == "WAV" and info.channels == 1 and 16000 <= info.samplerate <= 96000
            and cues[-1, 1] <= info.duration + .02 and 1 <= info.duration <= 90,
            "Expected complete mono Typecast WAV")
    source, rate = sf.read(wav_path)
    require(len(source) == info.frames and np.isfinite(source).all(), "Invalid waveform")
    x = signal.resample_poly(source, SR, rate)
    x = signal.sosfilt(signal.butter(2, 60, btype="highpass", fs=SR, output="sos"), x)

    # Preserve breaths and consonants, removing only quiet outer margins.
    voiced = np.flatnonzero(_rms(x) >= .0015)
    require(voiced.size > 0, "Missing narration")
    first, last = voiced[0] * HOP, (voiced[-1] + 1) * HOP
    require(first / SR >= cues[0, 0] - .4 and last / SR <= cues[-1, 1] + .4,
            "Speech outside the timed script")
    start = max(0, first - 3 * HOP)
    stop = min(len(x), last + 8 * HOP)
    x = x[start:stop]
    lead = max(0, 3 * HOP - (first - start))
    tail = max(0, 10 * HOP - (stop - last))
    x = np.pad(x, (lead, tail))
    cues = np.clip(cues + (lead - start) / SR, 0, len(x) / SR)
    x, cues = _shorten_pauses(x, cues)
    x, cues, speed = _fit(x, cues)
    active = _level(x)
    hits = np.flatnonzero(active)
    require(hits.size and np.diff(np.r_[-1, hits, len(active)]).max() <= 60,
            "Long silence in narration")

    # Resolve timing marks that include a punctuation pause against actual sound.
    speech = []
    for begin, finish in cues:
        left, right = round(begin * SR / HOP), round(finish * SR / HOP)
        audible = np.flatnonzero(active[left:right])
        require(audible.size >= 8, "Missing speech in beat")
        speech.append((max(begin, (left + audible[0]) * HOP / SR),
                       min(finish, (left + audible[-1] + 1) * HOP / SR)))

    # Round absolute boundaries to frames once. The waveform stays continuous.
    edges = [0]
    for (_, end), (begin, _) in zip(speech, speech[1:]):
        cut = begin - min(.36, (begin - end) / 2)
        edges.append(round(float(cut) * FPS))
    edges.append(len(x) // FRAME)
    lines = []
    for i, (cap, spoken, query, accent, src) in enumerate(beats):
        left, right = edges[i:i+2]
        begin, finish = speech[i]
        require(right - left >= 5 and begin - left / FPS <= .4 and right / FPS - finish <= .65,
                "Review speech and caption alignment")
        lines.append(dict(start=left/FPS, end=right/FPS, frames=right-left,
                          speech_start=float(begin), speech_end=float(finish), text=cap,
                          spoken=spoken, query=query, accent=accent, source=src, speed=speed))

    folder.mkdir(exist_ok=True, parents=True)
    sf.write(folder / "voice.wav", x, SR, subtype="PCM_24")
    write(folder / "captions.srt", "\n".join(
        f"{i}\n{stamp(line['start'])} --> {stamp(line['end'])}\n{line['text']}\n"
        for i, line in enumerate(lines, 1)))
    write(folder / "script.txt", "\n".join(line["text"] for line in lines)
          + "\n\n발음용 대본\n\n" + "\n".join(line["spoken"] for line in lines))
    return lines
