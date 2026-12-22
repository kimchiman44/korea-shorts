"""Pronunciation is an explicit second script. Each phrase has its own actual waveform."""
from functools import lru_cache
import hashlib, math
import numpy as np
import soundfile as sf
from scipy import signal
from .base import FPS,SR,CACHE,require,write,install,REV

@lru_cache(1)
def engine():
    from supertonic import TTS
    return TTS(model_dir=str(CACHE/"model"),auto_download=False,intra_op_num_threads=4,inter_op_num_threads=1)

def phrase(text,speed,voice):
    key=hashlib.sha256(f"{REV}:{text}:{speed}:{voice}:12".encode()).hexdigest()
    path=CACHE/"speech"/(key+".wav")
    if not path.exists():
        path.parent.mkdir(exist_ok=True,parents=True)
        tts=engine()
        np.random.seed(int(key[:8],16))
        raw,_=tts.synthesize(text,voice_style=tts.get_voice_style(voice),lang="ko",total_steps=12,speed=speed)
        x=signal.resample_poly(raw.ravel(),SR,tts.sample_rate)
        x=signal.sosfilt(signal.butter(2, 70, btype="highpass",fs=SR,output="sos"),x)
        # Trim only the outside. Internal consonants and breaths remain intact.
        step=SR//100
        energy=np.sqrt(np.mean(x[:len(x)//step*step].reshape(-1,step)**2,axis=1))
        active=np.flatnonzero(energy>max(.0015,energy.max()*.022))
        require(active.size>25 and np.isfinite(x).all(),"TTS missing / too short")
        x=x[max(0,(active[0]-4)*step):(active[-1]+7)*step].copy()
        x*=.112/np.sqrt(np.mean(energy[active]**2))
        x=.91*np.tanh(x/.91)
        fade=np.linspace(0,1,480)
        x[:480]*=fade
        x[-480:]*=fade[::-1]
        sf.write(path,x,SR,subtype='PCM_24')
    x,sr=sf.read(path)
    require(sr==SR and .45<len(x)/sr<6 and np.max(np.abs(x))>.05,"invalid phrase audio")
    return x

def stamp(t):
    whole,ms=divmod(round(t*1000),1000)
    return f"{whole//3600:02d}:{whole//60%60:02d}:{whole%60:02d},{ms:03d}"

def narrate(ep,folder,voice="F1"):
    install(voice)
    lines=[]; audio=[]; cursor=0
    for i,(cap,spoken,query,accent,src) in enumerate(ep['beats']):
        ending=i==len(ep["beats"])-1
        speed=ep.get('speeds',{}).get(str(i),1.05 if ending else 1.07 if i==0 or '?' in spoken else 1.13 if len(spoken)>=16 else 1.10)
        x=phrase(spoken,speed,voice)
        tail=.36 if ending else .14 if spoken.endswith(('.','?','!')) else .055
        pad=round(SR*(.06 if i==0 else .012))
        frames=math.ceil((len(x)+pad+int(tail*SR))*FPS/SR)
        count=frames*(SR//FPS)
        lines.append(dict(start=cursor/FPS,end=(cursor+frames)/FPS,frames=frames,
                          speech_start=cursor/FPS+pad/SR,speech_end=cursor/FPS+(pad+len(x))/SR,
                          text=cap,spoken=spoken,accent=accent,query=query,source=src,speed=speed))
        audio.append(np.pad(x,(pad,count-len(x)-pad)))
        cursor+=frames
    require(25<=cursor/FPS<=60,f"Review duration {cursor/FPS:.2f}s")
    sf.write(folder/'voice.wav',np.concatenate(audio),SR,subtype="PCM_24")
    write(folder/'captions.srt',"\n".join(f"{i+1}\n{stamp(l['start'])} --> {stamp(l['end'])}\n{l['text']}\n" for i,l in enumerate(lines)))
    write(folder/'script.txt','\n'.join(l['text'] for l in lines)+'\n\n발음용 대본\n\n'+'\n'.join(l['spoken'] for l in lines))
    return lines
