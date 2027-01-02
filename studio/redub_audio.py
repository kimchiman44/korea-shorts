"""Prepare an existing, time-aligned Typecast take for the Shorts renderer."""
import math
import re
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


def _shorten_pauses(samples, cues, emphasis=None):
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
        # Keep a little more space before a reveal than before ordinary copy.
        target = .52 if emphasis is None else (.36 if emphasis[i] else .26)
        if begin - end < (.68 if emphasis is None else target + .04):
            continue
        first, last = math.ceil(end * SR / HOP), math.floor(begin * SR / HOP)
        edges = np.flatnonzero(np.diff(np.r_[False, quiet[first:last], False])).reshape(-1, 2)
        if not len(edges):
            continue
        a, b = max(edges, key=lambda pair: pair[1] - pair[0])
        remove = min(round((begin - end - target) * SR), (b - a - 12) * HOP - len(fade),
                     len(samples) - minimum)
        if remove < 2 * HOP:
            continue
        pos = int((2 * first + a + b) * HOP - remove - len(fade)) // 2
        blend = ((1 - fade) * samples[pos:pos + len(fade)]
                 + fade * samples[pos + remove:pos + remove + len(fade)])
        samples = np.concatenate((samples[:pos], blend, samples[pos + remove + len(fade):]))
        cues[i:] -= remove / SR
    return samples, cues


def _tempo(samples, rate):
    raw = subprocess.run([
        "ffmpeg", "-nostdin", "-v", "error", "-f", "f32le", "-ac", "1", "-ar",
        str(SR), "-i", "pipe:0", "-af", f"atempo={rate:.8f}", "-f", "f32le", "pipe:1"
    ], input=samples.astype("<f4").tobytes(), capture_output=True, check=True).stdout
    output = np.frombuffer(raw, dtype="<f4").astype(float)
    require(abs(len(output) - len(samples) / rate) < .12 * SR, "Unexpected retiming drift")
    return output


_EMPHASIS = re.compile(
    r"\d|그런데|하지만|반전|오히려|놀랍게도|사실은|결국|최초|최대|최고|유일|"
    r"세계\s*기록|금메달|우승|성공|돌파|달성|국산화|독자\s*개발|"
    r"(?:한국|국내|우리)(?:에서|의)?\s*(?:기술|개발|생산)")


def _presence(samples):
    """Broad +2 dB peaking EQ at 2.65 kHz for consonant definition (Q 0.85)."""
    # Audio EQ Cookbook peaking biquad. Keep the bass and upper hiss neutral.
    gain = 10 ** (2 / 40)
    omega = 2 * math.pi * 2650 / SR
    middle = -2 * math.cos(omega)
    alpha = math.sin(omega) / (2 * .85)
    return signal.lfilter([1 + alpha * gain, middle, 1 - alpha * gain],
                          [1 + alpha / gain, middle, 1 - alpha / gain], samples)


def _newsroom(samples, cues, beats):
    """Pace audible phrases without splitting a continuous utterance."""
    # Punctuation can occupy an entire pause in the supplied character times.
    # Narrow the marks to actual sound before looking for quiet edit points.
    energy = _rms(samples)
    cues = cues.copy()
    for i, (begin, end) in enumerate(cues):
        # Only full blocks belong unambiguously to this cue. A partial block
        # could otherwise assign the next onset to the preceding pause.
        a, b = math.ceil(begin * SR / HOP), math.floor(end * SR / HOP)
        sound = np.flatnonzero(energy[a:b] >= .0015)
        require(sound.size >= 8, "Missing speech in beat")
        if sound[0] > 0:
            cues[i, 0] = (a + sound[0]) * HOP / SR
        if a + sound[-1] + 1 < b:
            cues[i, 1] = (a + sound[-1] + 1) * HOP / SR

    emphasis = [bool(_EMPHASIS.search(cap + " " + spoken)) for cap, spoken, *_ in beats]
    samples, cues = _shorten_pauses(samples, cues, emphasis)
    energy = _rms(samples)
    boundaries = [(0, 0)]
    for i in range(1, len(cues)):
        a = math.ceil(cues[i-1, 1] * SR / HOP)
        b = math.floor(cues[i, 0] * SR / HOP)
        # Never splice breaths, a trailing consonant or connected speech.
        # Typecast sometimes ends the timestamp before the final consonant.
        # Find an actual quiet run within the gap, leaving its audible edges intact.
        if b - a >= 7:
            quiet = energy[a:b] < .0015
            edges = np.flatnonzero(np.diff(np.r_[False, quiet, False])).reshape(-1, 2)
            if len(edges):
                u, v = max(edges, key=lambda pair: pair[1] - pair[0])
                if v - u >= 7:
                    boundaries.append((i, (2*a + u + v) * HOP // 2))
    boundaries.append((len(cues), len(samples)))

    rates = np.ones(len(cues))
    audio = []
    offset = 0
    for (i, left), (j, right) in zip(boundaries, boundaries[1:]):
        part = samples[left:right]
        # Never rush an entire sentence if it flows straight into the story.
        hook = i == 0 and len(part) < 5 * SR
        pace = 1.06 if hook else (.97 if any(emphasis[i:j]) else 1.)
        if pace != 1. and len(part) >= .5 * SR:
            part = _tempo(part, pace)
        rates[i:j] = (right - left) / len(part)
        cues[i:j] = ((cues[i:j] * SR - left) / rates[i] + offset) / SR
        audio.append(part)
        offset += len(part)

    # Smooth level changes over 40 ms. Even connected phrases can have focus.
    samples = np.concatenate(audio)
    for i, (begin, end) in enumerate(cues):
        if i and not emphasis[i]:
            continue
        part = samples[round(begin * SR):round(end * SR)]
        ramp = min(len(part) // 2, 2 * HOP)
        gain = 10 ** ((1.2 if i == 0 else .9) / 20)
        fade = np.linspace(1., gain, ramp)
        part[:ramp] *= fade
        part[ramp:-ramp] *= gain
        part[-ramp:] *= fade[::-1]
    return samples, cues, rates


MIN_TEMPO = .92


def _extend_quiet_gaps(samples, cues, target):
    """Recover small timing deficits without cutting words, breaths or the hook."""
    # Leave a millisecond of margin for sample rounding. Do not pad either end.
    need = math.ceil((target * MIN_TEMPO + .001) * SR) - len(samples)
    if need <= 0:
        return samples, cues
    energy = _rms(samples)
    gaps = []
    for i in range(1, len(cues)):
        end, start = cues[i-1, 1], cues[i, 0]
        # A single sentence break can grow by at most 120ms. Even after
        # retiming, a break we extend will still be shorter than 600ms.
        room = math.floor(min(.12, .55 - (start - end)) * SR)
        a, b = math.ceil(end * SR / HOP), math.floor(start * SR / HOP)
        if room <= 0 or b - a < 6:
            continue
        edges = np.flatnonzero(np.diff(np.r_[False, energy[a:b] < .0015, False])).reshape(-1, 2)
        if len(edges):
            u, v = max(edges, key=lambda pair: pair[1] - pair[0])
            if v - u >= 6:
                gaps.append((room, i, (2*a + u + v) * HOP // 2))
    require(sum(g[0] for g in gaps) >= need, "Review duration before retiming")
    # Distribute only the deficit. Allocate constrained gaps first, then
    # insert from right to left so the measured positions stay valid.
    edits = []
    for j, (room, i, pos) in enumerate(sorted(gaps)):
        n = min(room, math.ceil(need / (len(gaps) - j)))
        if n:
            edits.append((pos, i, n))
            need -= n
    fade = np.linspace(1., 0., HOP // 4)
    cues = cues.copy()
    for pos, i, n in sorted(edits, reverse=True):
        samples = np.concatenate((samples[:pos-len(fade)], samples[pos-len(fade):pos] * fade,
                                  np.zeros(n), samples[pos:pos+len(fade)] * fade[::-1],
                                  samples[pos+len(fade):]))
        cues[i:] += n / SR
    return samples, cues


def _fit(samples, cues):
    """Change tempo only near the duration limits, without changing pitch."""
    low, high = max(25, 1.5 * len(cues)), min(60, 3 * len(cues))
    seconds = len(samples) / SR
    speed = 1.
    if not low <= seconds <= high:
        require(low < high, "Scene count incompatible with delivery duration")
        target = min(high - .15, max(low + .15, seconds))
        if seconds < MIN_TEMPO * target:
            samples, cues = _extend_quiet_gaps(samples, cues, target)
            seconds = len(samples) / SR
        rate = seconds / target
        require(MIN_TEMPO <= rate <= 1.18, "Review duration before retiming")
        # atempo acts once on the full reading. No word-level splices or repitching.
        samples = _tempo(samples, rate)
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


def sync(ep, folder, wav_path, timings, *, dynamic=False):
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
    if dynamic:
        # Keep at least 100 ms before the first voiced onset when trimming
        # a quiet inhalation. Do not trim past the first supplied speech cue.
        onsets = np.flatnonzero(_rms(x) >= .005)
        if onsets.size:
            first = max(first, min((onsets[0] - 2) * HOP, round(cues[0, 0] * SR)))
    start = max(0, first - 3 * HOP)
    stop = min(len(x), last + 8 * HOP)
    x = x[start:stop]
    lead = max(0, 3 * HOP - (first - start))
    tail = max(0, 10 * HOP - (stop - last))
    x = np.pad(x, (lead, tail))
    cues = np.clip(cues + (lead - start) / SR, 0, len(x) / SR)
    if dynamic:
        x, cues, rates = _newsroom(x, cues, beats)
    else:
        x, cues = _shorten_pauses(x, cues)
        rates = np.ones(len(cues))
    x, cues, speed = _fit(x, cues)
    if dynamic:
        x = _presence(x)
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
                          spoken=spoken, query=query, accent=accent, source=src,
                          speed=float(rates[i] * speed)))

    folder.mkdir(exist_ok=True, parents=True)
    sf.write(folder / "voice.wav", x, SR, subtype="PCM_24")
    write(folder / "captions.srt", "\n".join(
        f"{i}\n{stamp(line['start'])} --> {stamp(line['end'])}\n{line['text']}\n"
        for i, line in enumerate(lines, 1)))
    write(folder / "script.txt", "\n".join(line["text"] for line in lines)
          + "\n\n발음용 대본\n\n" + "\n".join(line["spoken"] for line in lines))
    return lines
