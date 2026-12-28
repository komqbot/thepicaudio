"""Display timestamps and bounded local frame decoding with the bundled FFmpeg."""
from bisect import bisect_left, bisect_right
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
import hashlib
import math
from pathlib import Path
import re
import subprocess

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageOps

from .audio_recipe import digest

STILLS = {".png",".jpg",".jpeg",".webp"}
MOVIES = {".mp4",".mov",".webm"}
MAX_FRAMES = 18000
MAX_PIXELS = 4096 * 2160
MAX_SECONDS = 600


def execute(*args, capture=False):
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-hide_banner", "-xerror", *map(str,args)]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
                          stderr=subprocess.PIPE, timeout=240)
    if proc.returncode:
        raise ValueError(proc.stderr.decode(errors="replace")[-1200:])
    return proc


def video_input(path):
    return ["-protocol_whitelist","file","-format_whitelist","mov,matroska,webm","-i",str(path)]


def sample(seconds, rate=48000):
    if type(seconds) not in (int,float) or not math.isfinite(seconds) or abs(seconds)>3600:
        raise ValueError("Invalid seconds")
    return int((Decimal(str(seconds))*rate).to_integral_value(rounding=ROUND_HALF_UP))


def still(path):
    with Image.open(path) as im:
        if im.format not in ("JPEG","WEBP","PNG") or im.width*im.height > MAX_PIXELS or getattr(im,"is_animated",False):
            raise ValueError("Expected a static PNG, JPEG or WebP up to 4096x2160 pixels")
        rgba = ImageOps.exif_transpose(im).convert("RGBA")
        base = Image.new("RGB",rgba.size)
        base.paste(rgba,mask=rgba.getchannel("A"))
        return base


def metadata(log):
    header = log.split("Stream mapping:")[0]
    streams = []
    for line in header.splitlines():
        found = re.search(r"Stream #0:(\d+).*?: (Video|Audio): (\w+)",line)
        if not found:
            continue
        index, kind, codec = found.groups()
        item = dict(index=int(index),type=kind.lower(),codec=codec,description=line.strip()[:512])
        if kind=="Audio":
            match = re.search(r"(\d+) Hz,\s*([^,]+)",line)
            if match:
                layout = match[2].strip()
                item.update(sample_rate_hz=int(match[1]),layout=layout,
                            channels={"mono":1,"stereo":2,"5.1":6,"5.1(side)":6,"7.1":8}.get(layout))
        streams.append(item)
    return streams


def inspect_video(path):
    # Use integer PTS with the filter time base; rounded pts_time is only for display.
    proc = execute("-copyts",*video_input(path),"-map","0:v:0","-an","-sn","-dn",
                   "-vf","showinfo=checksum=0,scale=96:54:flags=area,format=gray",
                   "-frames:v",MAX_FRAMES+1,"-fps_mode","passthrough","-pix_fmt","gray",
                   "-f","rawvideo","pipe:1",capture=True)
    log = proc.stderr.decode(errors="replace")
    config = re.search(r"config in time_base:\s*(\d+/\d+), frame_rate:\s*(\d+/\d+)",log)
    records = re.findall(r"\bn:\s*(\d+)\s+pts:\s*(-?\d+)\s+pts_time:\S+\s+duration:\s*(-?\d+|N/A).*?\bs:(\d+)x(\d+)",log)
    if (not config or not records or len(records) > MAX_FRAMES or
            len(proc.stdout) != len(records)*96*54):
        raise ValueError("Cannot recover bounded per-frame PTS; check FFmpeg showinfo or provide a shorter clip")
    tb = Fraction(config[1])
    fps = Fraction(config[2]) if not config[2].endswith("/0") else 0
    times = [int(row[1]) for row in records]
    if any(a >= b for a,b in zip(times,times[1:])) or len({r[3:] for r in records})!=1:
        raise ValueError("Expected increasing PTS and fixed display size")
    start = times[0]
    width, height = map(int,records[0][3:])
    if width * height > MAX_PIXELS:
        raise ValueError("Video resolution exceeds limit")
    deltas = np.diff(times)
    last = records[-1][2]
    estimated = last in ("N/A","0","-1")
    if estimated:
        interval = int(np.median(deltas)) * tb if len(deltas) else 1 / fps if fps else 0
    else:
        interval = int(last)*tb
    stamps = [float((t-start)*tb) for t in times]
    duration = stamps[-1] + float(interval)
    if not 0 < duration <= MAX_SECONDS or interval <= 0:
        raise ValueError("Invalid video duration or over 600 seconds")
    streams = metadata(log)
    video = next(v for v in streams if v["type"]=="video")
    thumbs = np.frombuffer(proc.stdout, np.uint8).reshape(-1,54,96)
    diffs = [0.]
    for old,new in zip(thumbs,thumbs[1:]):
        diffs.append(float(np.abs(new.astype(np.int16) - old).mean()/255))
    return dict(kind="video",width=width,height=height,frames=len(stamps),duration_s=duration,
                time_base=str(tb),start_pts=start,start_s=float(start*tb),last_duration_estimated=estimated,
                fps=float(fps) or None,average_fps=len(stamps)/duration,
                variable_intervals=bool(len(deltas) and np.ptp(deltas)>1),
                video=video,audio=[s for s in streams if s["type"]=="audio"]), stamps, diffs


class Picture:
    def __init__(self, path, fps=None, still_duration=None):
        self.path = Path(path).resolve(strict=True)
        self.images = []
        if self.path.is_dir():
            self.images = sorted([p for p in self.path.iterdir() if p.suffix.lower() in STILLS],
                                 key=lambda p:p.name)
            if not self.images or not fps or not 1 <= fps <= 240 or still_duration is not None:
                raise ValueError("Sequence needs image files and --fps 1..240")
        elif self.path.suffix.lower() in STILLS:
            self.images = [self.path]
            if fps is not None:
                raise ValueError("Use --still-duration for one image")
        elif self.path.suffix.lower() in MOVIES and fps is None and still_duration is None:
            self.info, self.times, self.diffs = inspect_video(self.path)
        else:
            raise ValueError("Expected MP4/MOV/WebM, PNG/JPEG/WebP, or a directory with --fps")
        if self.images:
            self.inspect_images(fps,still_duration)
        self.info.update(path=str(self.path),sha256=self.hash())

    def hash(self):
        if not self.images or self.path.is_file():
            return digest(self.path)
        h = hashlib.sha256()
        for p in self.images:
            h.update(p.name.encode("utf8")+b"\0"+bytes.fromhex(digest(p)))
        return h.hexdigest()

    def inspect_images(self,fps,duration):
        n = len(self.images)
        if n > MAX_FRAMES or (fps and n/fps > MAX_SECONDS):
            raise ValueError("Sequence too long")
        self.diffs = []
        old = None
        for p in self.images:
            if p.is_symlink() or p.resolve().parent != self.path.parent and self.path.is_file():
                raise ValueError("Invalid image path")
            im = still(p)
            if old is not None and im.size != size:
                raise ValueError("Sequence dimensions must match")
            size = im.size
            new = np.array(im.convert("L").resize((96,54)),dtype=np.int16)
            self.diffs.append(0. if old is None else float(np.abs(new-old).mean()/255))
            old = new
        if duration is not None and not 0 < duration <= MAX_SECONDS:
            raise ValueError("Bad image hold duration")
        self.times = [i/fps for i in range(n)] if fps else [0.]
        self.info = dict(kind="sequence" if fps else "image",width=size[0],height=size[1],
                         frames=n,duration_s=n/fps if fps else duration,fps=fps,
                         time_base=str(1/Fraction(str(fps))) if fps else None,
                         start_pts=0,start_s=0,audio=[],variable_intervals=False,
                         last_duration_estimated=False,files=[p.name for p in self.images])

    def at(self,t):
        if not math.isfinite(t) or t < 0 or (self.info["duration_s"] is not None and t>=self.info["duration_s"]):
            raise ValueError("Time outside scene")
        return bisect_right(self.times,t+1e-10)-1

    def span(self,start,end):
        total = self.info["duration_s"]
        if total is None:
            raise ValueError("Still image needs --still-duration")
        end = total if end is None else end
        if not 0 <= start < end <= total+1e-7:
            raise ValueError("Invalid time range")
        first = self.at(start)
        stop = bisect_left(self.times,end-1e-10)
        until = self.times[stop] if stop<len(self.times) else total
        return first,stop,self.times[first],until

    def select(self,start=0,end=None,times=None,interval=None,limit=128):
        if self.info["duration_s"] is None:
            if start or end is not None or times and times != [0]:
                raise ValueError("A still has no observed motion timing")
            return [0]
        first,stop,a,b = self.span(start,end)
        if times is not None:
            if interval is not None or any(not start <= t < b for t in times):
                raise ValueError("Invalid explicit times")
            indices = [self.at(t) for t in times]
        elif interval is not None:
            if not .000001 <= interval <= MAX_SECONDS or math.ceil((b-start)/interval)>limit:
                raise ValueError("Invalid or excessive frame interval selection")
            indices = [self.at(start+i*interval) for i in range(math.ceil((b-start)/interval))
                       if start+i*interval < b-1e-10]
        else:
            indices = list(range(first,stop))
        if not 1 <= len(indices) <= limit:
            raise ValueError(f"Select 1..{limit} frames")
        return indices

    def candidates(self,cut=.28,motion=.04):
        if not 0<cut<=1 or not 0<motion<=1:
            raise ValueError("Use thresholds in (0,1]")
        events = []
        for i in range(1,len(self.times)):
            delta = self.diffs[i] - self.diffs[i-1]
            if self.diffs[i] >= cut or abs(delta) >= motion:
                events.append(dict(frame=i,time_s=self.times[i],difference=self.diffs[i],
                                   change=delta,cut=self.diffs[i]>=cut,motion_change=abs(delta)>=motion))
        return events

    def extract(self,indices,folder):
        unique = sorted(set(indices))
        paths = {i:folder/f"frame-{i:06}.png" for i in unique}
        if self.images:
            for i,file in paths.items():
                still(self.images[i]).save(file)
        else:
            expression = "+".join(f"eq(n\\,{i})" for i in unique)
            execute("-v","error",*video_input(self.path),"-map","0:v:0","-an",
                    "-vf","select="+expression,"-fps_mode","passthrough",
                    "-start_number",0,folder/"extract-%06d.png")
            for counter,dest in enumerate(paths.values()):
                (folder/f"extract-{counter:06}.png").rename(dest)
        return [dict(index=i,time_s=self.times[i],file=paths[i].name) for i in indices]


def contact(picture,items,folder,columns,width):
    if not 1 <= columns <= 10 or not 120 <= width <= 1280:
        raise ValueError("Invalid contact sheet layout")
    cols = min(columns,len(items))
    h = round(width*picture.info["height"]/picture.info["width"])
    size = (cols*width, math.ceil(len(items)/cols)*(h+26))
    if size[0]*size[1] > 32000000:
        raise ValueError("Sheet exceeds 32 MP")
    page = Image.new("RGB",size,"#101820")
    draw = ImageDraw.Draw(page)
    for i,record in enumerate(items):
        x,y = i%cols*width,i//cols*(h+26)
        with Image.open(folder/record["file"]) as im:
            im.thumbnail((width,h))
            page.paste(im,(x,y))
        draw.text((x+6,y+h+4),f'{record["time_s"]:.6f}s  #{record["index"]}',fill="white")
    page.save(folder/"contact.png")
