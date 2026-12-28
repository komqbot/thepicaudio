"""Reference playback renders: never alter the master, picture or its original tracks."""
from pathlib import Path
import math
import re
import shutil
import string
from tempfile import TemporaryDirectory

import imageio_ffmpeg
import numpy as np
import soundfile as sf

from .audio_analysis import db, loudness
from .audio_io import read_audio, write_wav
from .audio_processing import resampled
from .audio_recipe import digest, local
from .mix_sources import load_json
from .picture_media import Picture, execute, inspect_video, sample, still, video_input

RATE = 48000
MAX_FRAMES = 60*RATE


def soundtrack(pic, index, offset, n):
    if index not in range(len(pic.info["audio"])):
        raise ValueError("Missing original audio stream")
    # Keep the media clock until after padding/trim at the first displayed video frame.
    start = pic.info["start_s"] + offset
    shift = f"asetpts=PTS-({start:.12f})/TB,aresample={RATE}:async=1:first_pts=0"
    proc = execute("-v","error","-copyts",*video_input(pic.path),"-map",f"0:a:{index}",
                   "-vn","-ac",2,"-af",f"{shift},apad=whole_len={n},atrim=end_sample={n}",
                   "-ar",RATE,"-c:a","pcm_f32le","-f","f32le","pipe:1",capture=True)
    y = np.frombuffer(proc.stdout,dtype="<f4").reshape(-1,2)
    if len(y)!=n or not np.isfinite(y).all():
        raise ValueError("Unexpected audio length or samples")
    return y


def master(path, start, n, srclength, fit, origin):
    info = sf.info(path)
    if (info.format not in ("WAV","WAVEX","FLAC","AIFF") or info.channels not in (1,2)
            or not 8000<=info.samplerate<=192000 or not 0<info.frames<=info.samplerate*60):
        raise ValueError("Expected a finite mono/stereo master up to 60s")
    x, sr, meta = read_audio(path,memory_only=True)
    if sr != RATE:
        x = resampled(x,sr,RATE)
    if x.shape[1] == 1:
        x = np.repeat(x,2,axis=1)
    expected = srclength if origin=="project" else n
    delta = len(x)-expected
    if not fit and abs(delta)>1:
        raise ValueError(f"Length mismatch: decoded {len(x)} expected {expected}. Check --origin or allow --fit")
    a = start if origin=="project" else 0
    y = np.zeros((n,2),dtype=np.float32)
    part = x[a:a+n]
    y[:len(part)] = part
    return y,dict(source=meta,origin=origin,length_error_samples=delta,padded_samples=n-len(part),
                  start_sample=a,cropped_after_samples=max(0,len(x)-a-n))


def measure(y):
    if not np.isfinite(y).all():
        raise ValueError("Nonfinite preview samples")
    warnings = []
    level,tp = loudness(y,RATE,warnings)
    pk = float(abs(y).max())
    return dict(rms_dbfs=db(float(np.mean(np.square(y,dtype=float))**.5)),
                integrated_lufs=level,true_peak_dbtp=tp,sample_peak=pk,warnings=warnings)


def prepare_video(pic, folder, first, stop, duration, transcode):
    out = folder/"picture.mp4"
    if not pic.images and not first and stop==len(pic.times) and not transcode:
        video = pic.info["video"]
        if (video["codec"]=="h264" and "yuv420p(" in video["description"]
                and min(pic.info["width"],pic.info["height"])>=2 and abs(pic.info["start_s"])<1e-8):
            try:
                execute("-v","error",*video_input(pic.path),"-map","0:v:0","-an","-c:v","copy",
                        "-map_metadata","-1","-movflags","+faststart",out)
                validate_picture(pic,out,first,stop,duration)
                return out,"copy"
            except (RuntimeError,ValueError):
                out.unlink(missing_ok=True)
    if pic.images:
        if pic.info["kind"]=="image":
            im = folder/"still.png"
            still(pic.images[0]).save(im)
            inputs = ["-loop",1,"-framerate",25,"-i",im,"-t",duration]
        else:
            if (stop-first)*pic.info["width"]*pic.info["height"]>300_000_000:
                raise ValueError("Use a smaller image sequence or shorter segment")
            for i,p in enumerate(pic.images[first:stop]):
                still(p).save(folder/f"seq-{i:06}.png",compress_level=1)
            inputs = ["-framerate",pic.info["fps"],"-i",folder/"seq-%06d.png"]
        filters = []
    else:
        inputs = video_input(pic.path)
        filters = [f"trim=start_frame={first}:end_frame={stop}","setpts=PTS-STARTPTS"]
    filters.extend(["pad=ceil(iw/2)*2:ceil(ih/2)*2","format=yuv420p"])
    execute("-v","error",*inputs,"-map","0:v:0","-an","-sn","-dn","-vf",",".join(filters),
            "-fps_mode","passthrough","-enc_time_base:v","filter","-c:v","libx264","-threads",2,
            "-preset","veryfast","-crf",17,"-movflags","+faststart","-map_metadata","-1",out)
    validate_picture(pic,out,first,stop,duration)
    return out,"libx264"


def validate_picture(pic,path,first,stop,duration):
    info, times, _ = inspect_video(path)
    if pic.info["kind"] == "image":
        drift = 0.
        tolerance = .040001
    else:
        if stop-first != len(times):
            raise ValueError("Unexpected rendered frame count")
        drift = max(abs(t-(v-pic.times[first])) for t,v in zip(times,pic.times[first:stop]))
        tolerance = .002
    if abs(info["start_s"])>.001 or drift>.001 or abs(info["duration_s"] - duration)>tolerance:
        raise ValueError(f"Video timing mismatch: {drift}s PTS drift or {info['duration_s']-duration}s end difference")
    return dict(frames=len(times),duration_s=info["duration_s"],max_pts_error_s=drift,
                width=info["width"],height=info["height"],codec=info["video"]["codec"])


def verify(pic, dest, first, stop, duration, expected):
    check = validate_picture(pic,dest,first,stop,duration)
    # Read actual decoded AAC PTS and compare a high-energy window against the PCM preview.
    proc = execute("-copyts",*video_input(dest),"-map","0:a:0","-vn","-af","ashowinfo",
                   "-c:a","pcm_f32le","-f","f32le","pipe:1",capture=True)
    info = proc.stderr.decode(errors="replace")
    pts = re.search(r"n:\s*0 pts:\s*(-?\d+) pts_time:(\S+).*?channels:(\d+).*?rate:(\d+)",info)
    if not pts or int(pts[3]) != 2 or int(pts[4]) != RATE:
        raise ValueError("Unknown decoded audio layout")
    pcm = np.frombuffer(proc.stdout,dtype="<f4").reshape(-1,2)
    extra = len(pcm) - len(expected)
    if abs(extra)>1024 or abs(float(pts[2]))>1/RATE or not np.isfinite(pcm).all():
        raise ValueError(f"AAC length/start mismatch: {extra} samples at {pts[2]}s")
    index,channel = np.unravel_index(abs(expected).argmax(),expected.shape)
    # Coarse event alignment estimator only; a periodic waveform can be ambiguous.
    lo,hi = max(0,index-4800),min(len(expected),index+9600,len(pcm))
    lag = similarity = None
    if hi-lo>=128 and abs(expected[index,channel])>1e-6:
        a,b = expected[lo:hi,channel].astype(float),pcm[lo:hi,channel].astype(float)
        if np.std(a)>1e-7 and np.std(b)>1e-7:
            a -= a.mean()
            b -= b.mean()
            corr = np.correlate(b[::4],a[::4],"full")
            center = len(a[::4])-1
            margin = min(240,center)
            coarse = (corr[center-margin:center+margin+1].argmax()-margin)*4
            limit = min(1024,len(a)//3)
            offsets = range(max(-limit,coarse-4),min(limit,coarse+4)+1)
            def score(d):
                return float(b[max(0,d):len(b)+min(0,d)] @ a[max(0,-d):len(a)-max(0,d)])
            best = max(offsets,key=score,default=0)
            lag = int(best)
            similarity = score(lag)/(np.linalg.norm(a)*np.linalg.norm(b))
    tp = measure(pcm)
    return check | dict(decoded_audio_frames=len(pcm),aac_extra_frames=extra,
                        audio_start_s=float(pts[2]),alignment_lag_frames=lag,
                        correlation=similarity,decoded=tp)


def copy_audio(source, dst, stems, record):
    dst.mkdir()
    shutil.copyfile(source,dst/"master.wav")
    links = ["master.wav"]
    if stems:
        log = load_json(source.parent/"provenance.json")
        if log["output_sha256"] != digest(source):
            raise ValueError("Master and provenance disagree")
        for name,sha in log["hashes"].items():
            if name.startswith(("track-","bus-")) and Path(name).name==name and name.endswith(".wav"):
                path = local(source.parent,name)
                if digest(path)!=sha:
                    raise ValueError("Stem changed")
                shutil.copyfile(path,dst/name)
                links.append(name)
    record.update(files=links,hashes={name:digest(dst/name) for name in links})


def render(pic, folder, args, log):
    first,stop,a,b = pic.span(args.start,args.end)
    start = sample(a)
    n = sample(b)-start
    if not 1<=n<=MAX_FRAMES:
        raise ValueError("Expected clip up to 60s")
    inputs = [Path(p).resolve(strict=True) for p in args.audio]
    if not 1<=len(inputs)<=3 or len(set(inputs))!=len(inputs):
        raise ValueError("Expected 1..3 distinct WAV inputs")
    if args.mode=="mix" and not pic.info["audio"]:
        raise ValueError("Expected original audio for mix mode")
    if args.audio_track<0 or (pic.info["audio"] and args.audio_track>=len(pic.info["audio"])):
        raise ValueError("No selected audio track")
    for value in (args.original_db,args.effects_db):
        if not -120 <= value <= 24:
            raise ValueError("Gain outside -120..24 dB")
    total = sample(pic.info["duration_s"])
    warnings = log["warnings"]
    gain = lambda level: 10**(level/20)
    original = None
    if pic.info["audio"] and (args.mode=="mix" or args.command=="compare"):
        original = soundtrack(pic,args.audio_track,a,n)
    log.update(range_s=[a,b],requested_s=[args.start,args.end],frames_48k=n,
               audio_track=args.audio_track,mode=args.mode,variants=[],original_db=args.original_db,
               effects_db=args.effects_db)
    tracks = []
    for path in inputs:
        sha = digest(path)
        x, record = master(path,start,n,total,args.fit,args.origin)
        record.update(sha256=sha,level=measure(x))
        if record["length_error_samples"]:
            warnings.append(f"{path.name}: length difference {record['length_error_samples']} samples")
        log["variants"].append(record)
        tracks.append(x)
    if args.blind:
        import secrets
        paired = list(zip(log["variants"],tracks))
        secrets.SystemRandom().shuffle(paired)
        log["variants"],tracks = map(list,zip(*paired))
    key = None
    if args.match and len(tracks)>1:
        key = "integrated_lufs" if all(v["level"]["integrated_lufs"] is not None for v in log["variants"]) else "rms_dbfs"
    levels = [v["level"].get(key) for v in log["variants"]] if key else []
    if key and None in levels:
        key = None
        warnings.append("Silence: disabled matching for all")
    log["match_metric"] = key
    with TemporaryDirectory(dir=folder) as temp:
        scratch = Path(temp)
        image,log["video_mode"] = prepare_video(pic,scratch,first,stop,b-a,args.transcode)
        candidates = []
        for i,(record,x) in enumerate(zip(log["variants"],tracks)):
            adjust = min(levels)-levels[i] if key else 0
            record.update(letter=string.ascii_uppercase[i],match_db=adjust)
            if args.command=="compare":
                copy_audio(Path(record["source"]["path"]),folder/record["letter"],args.stems,record)
            fx = x*gain(adjust+args.effects_db)
            if args.mode=="mix":
                fx = fx+original*gain(args.original_db)
            candidates.append((record,fx))
        if args.command=="compare":
            candidates.insert(0,(dict(letter="original"),original if original is not None else np.zeros_like(tracks[0])))
        headroom = max(1.,max(float(np.max(abs(x))) for _,x in candidates)/.89)
        log["common_gain_db"] = -20*math.log10(headroom)
        for record,x in candidates:
            label = record["letter"]
            dest = folder/(label+".mp4" if args.command=="compare" else "preview.mp4")
            prepared = x/headroom
            tempwav = scratch/f"{label}.wav"
            write_wav(tempwav,prepared,RATE)
            execute("-v","error","-i",image,"-i",tempwav,"-map","0:v:0","-map","1:a:0",
                    "-c:v","copy","-c:a","aac","-b:a","192k","-ar",RATE,"-movflags","+faststart",
                    "-map_metadata","-1",dest)
            record.update(file=dest.name,video_sha256=digest(dest),preview=measure(prepared),
                          check=verify(pic,dest,first,stop,b-a,prepared))
            check = record["check"]
            if check["correlation"] is None or check["correlation"]<.8 or abs(check["alignment_lag_frames"])>8:
                warnings.append(f"{label}: verify onset manually; correlation uncertain or delayed")
            peak = check["decoded"]["true_peak_dbtp"]
            if (peak is not None and peak >= 0) or check["decoded"]["sample_peak"]>=1:
                warnings.append(f"{label}: encoded playback may clip")
            if label=="original":
                log["original"] = record
            elif digest(Path(record["source"]["path"])) != record["sha256"]:
                raise ValueError("Master changed during render")
        if args.command=="compare":
            from .picture_report import report
            report(pic,folder,log,args)
