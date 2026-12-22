"""Mix speech and explicitly cleared, user-supplied audio files. No remote audio."""
import json
import subprocess
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy import ndimage
from .base import SR, ROOT, digest, read, require, write

def _gain(db):
    return 10**(db/20)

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



def mix(folder: Path, scenes: list[dict], style: str):
    voice, sr = sf.read(folder/"voice.wav", dtype="float32")
    require(sr==SR and voice.ndim==1 and np.isfinite(voice).all() and voice.std()>.001,"Invalid speech")
    extra=np.zeros((len(voice),2),np.float32)
    library=ROOT/"cleared"
    manifest=library/"rights.json"
    used=[]
    if manifest.exists():
        for item in read(manifest):
            if item['style'] not in (style,'all'):continue
            require(item.get('commercial_edit_allowed') is True and item.get("credit") and item.get("origin"),"Audio rights missing")
            path=(library/item['file']).resolve()
            require(library.resolve() in path.parents and path.suffix=='.wav' and digest(path)==item['sha256'],"Audio changed")
            track,rate=sf.read(path,dtype="float32",always_2d=True)
            require(rate==SR and track.shape[1] in (1,2) and np.isfinite(track).all(),"Expected 48 kHz WAV")
            cue=item["cue"]
            starts=[0] if cue=="bed" else [round(s['start']*SR) for s in scenes if cue and s['fx']==cue]
            if not starts:continue
            for start in starts:
                cut=track[:len(voice)-start].copy()
                cut*=min(1.,(.019 if cue=='bed' else .012)/max(float(cut.std()),1e-6))
                length=min(len(cut),round(SR*(.6 if cue=='bed' else .025)))
                if length:cut[-length:]*=np.linspace(1,0,length)[:,None]
                extra[start:start+len(cut)]+=cut
            used.append(item)
        extra*=_duck(voice)[:,None]
    raw=voice[:,None]+extra
    out,report=_normalize(raw)
    report.update(sample_rate=SR,channels=2,samples=len(voice),style=style,cleared_audio=used)
    write(folder/"audio.json",report)
    require(abs(report["lufs"]+15)<=.7 and report["true_peak_dbtp"]<=-1.75,"Review audio normalization")
    sf.write(folder/"mix.wav",out,SR,subtype="PCM_24")
