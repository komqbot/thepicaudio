"""Bounded search measurements and read-only, best-effort RIFF metadata."""
import re
import struct
import xml.etree.ElementTree as ET

import numpy as np
import soundfile as sf

from . import audio_analysis as analysis

VERSION = 1
MAX_SAMPLES = 2_880_000
AUDIO_TYPES = {".wav",".wavex",".wave",".bwf",".rf64",".flac",".aiff",".aif",".aifc",
               ".mp3",".ogg",".oga",".opus",".caf",".au",".w64",".wma",".m4a",".aac",
               ".ac3",".mka",".webm",".aifc",".wv",".ape",".amr",".mid",".midi"}
SCALARS = ("peak", "rms_dbfs", "integrated_lufs", "crest_db", "centroid_hz", "rolloff85_hz",
           "flatness", "onset_count", "onset_density", "silence_ratio", "stereo_correlation",
           "dynamic_db", "low", "mid", "high")


def decode(data):
    raw = data.split(b"\0", 1)[0]
    for encoding in ("utf-8-sig", "cp949", "cp1252"):
        try:
            return raw.decode(encoding).strip()
        except UnicodeError:
            pass
    return raw.decode("utf8", errors="replace").strip()


def parse_chunk(name, data):
    if name == b"bext" and len(data) >= 346:
        return dict(description=decode(data[:256]), originator=decode(data[256:288]),
                    originator_reference=decode(data[288:320]), date=decode(data[320:330]),
                    time=decode(data[330:338]), time_reference=int.from_bytes(data[338:346],"little"))
    if name == b"LIST" and data.startswith(b"INFO"):
        result = {}
        pos = 4
        while pos + 8 <= len(data):
            code, length = struct.unpack_from("<4sI", data, pos)
            pos += 8
            if pos + length > len(data):
                raise ValueError("Truncated INFO field")
            result[code.decode("ascii", errors="replace")] = decode(data[pos:pos+length])
            pos += length + length % 2
        return result
    if name == b"iXML":
        xml = data.rstrip(b"\0").decode("utf-8-sig")
        if "<!" in xml or "\0" in xml:
            raise ValueError("Unsupported iXML declarations")
        root = ET.fromstring(xml)
        tags = {}
        for item in root.iter():
            if item.text and item.text.strip():
                tags.setdefault(item.tag.split("}")[-1].upper(), []).append(item.text.strip())
        return tags
    return {}


def riff(path, warnings):
    tags = {}
    with path.open("rb") as stream:
        header = stream.read(12)
        if header[:4] != b"RIFF" or header[8:] != b"WAVE":
            return tags
        end = path.stat().st_size
        if int.from_bytes(header[4:8],"little") + 8 > end:
            raise ValueError("Truncated RIFF")
        remaining = 1024**2
        for _ in range(4096):
            head = stream.read(8)
            if len(head) != 8:
                break
            key, size = struct.unpack("<4sI", head)
            start = stream.tell()
            if start + size > end:
                raise ValueError("Incomplete WAV chunk")
            if key in (b"LIST", b"bext", b"iXML"):
                if size > remaining:
                    warnings.append("Metadata size limit reached")
                else:
                    remaining -= size
                    try:
                        parsed = parse_chunk(key, stream.read(size))
                        if parsed:
                            tags.setdefault(key.decode(), {}).update(parsed)
                    except (UnicodeError, ValueError, ET.ParseError) as exc:
                        warnings.append(f"{key!r}: {exc}")
            stream.seek(start + size + size % 2)
    return tags


def labels(path, embedded):
    info = embedded.get("LIST", {})
    xml = embedded.get("iXML", {})
    named = embedded.get("tags", {})
    bext = embedded.get("bext", {})
    descriptions = [bext.get("description"), info.get("ISBJ"), info.get("ICMT"),
                    named.get("title"), named.get("comment"), *xml.get("DESCRIPTION", []),
                    *xml.get("NOTE", [])]
    words = [info.get("IKEY"), named.get("genre"), *xml.get("KEYWORDS", []),
             *xml.get("TAGS", [])]
    tokens = sorted({w.strip() for s in words if s for w in re.split(r"[,;|]", s) if w.strip()})
    code = re.match(r"^([A-Z]{2,12}[A-Za-z0-9]{1,15})(?:-[^_]*)?_(.+)", path.stem)
    category = (xml.get("CATEGORY") or xml.get("CATID") or
                [info.get("IGNR") or (code[1] if code else None)])[0]
    return dict(description=" ".join(dict.fromkeys(s for s in descriptions if s)),
                keywords=tokens, category=category, possible_catid=code[1] if code else None)


def features(x, sr, profile, warnings):
    peak = float(np.max(np.abs(x)))
    rms = float(np.sqrt(np.mean(np.square(x, dtype=float))))
    block, rms_curve = analysis.block_rms(x, sr)
    silence = float(np.diff(np.r_[np.arange(0,len(x),block),len(x)])[rms_curve <= .001].sum()/len(x))
    spec, attacks, _ = analysis.spectrum(x, sr, display=False)
    result = dict.fromkeys(SCALARS)
    result.update(peak=peak, rms_dbfs=analysis.db(rms), crest_db=analysis.db(peak/rms) if rms else None,
                  silence_ratio=silence, stereo_correlation=analysis.stereo_correlation(x),
                  analyzed_s=len(x)/sr)
    if rms and len(rms_curve) >= 2:
        p10, p90 = np.percentile(rms_curve,[10,90])
        result["dynamic_db"] = analysis.db(max(p90,1e-6)/max(p10,1e-6))
    result["bands"] = None
    if spec["centroid_hz"] is not None:
        bands = spec["band_energy_fraction"]
        result.update(centroid_hz=spec["centroid_hz"], flatness=spec["flatness"],
                      rolloff85_hz=spec["rolloff85_hz"], bands=bands)
        for key, lo, hi in (("low",0,250),("mid",250,2000),("high",2000,np.inf)):
            if lo < sr/2:
                result[key] = sum(v for k,v in bands.items() if lo <= int(k.split("-")[0]) < hi)
        if len(x) >= 4096:
            result.update(onset_count=len(attacks), onset_density=len(attacks)*sr/len(x))
    if profile == "standard" and rms and len(x) >= .4 * sr and x.shape[1] <= 2:
        result["integrated_lufs"] = analysis.loudness(x, sr, warnings)[0]
    return result


def inspect_file(path, profile):
    warnings = []
    with sf.SoundFile(path) as f:
        sr, ch, n = f.samplerate, f.channels, f.frames
        if not 1 <= ch <= 32 or n <= 0 or sr <= 0:
            raise ValueError("Invalid channel count, frames or rate")
        embedded = dict(tags=f.copy_metadata())
        if f.format in ("WAV","WAVEX"):
            embedded.update(riff(path, warnings))
        limit = min(n, 30 * sr, MAX_SAMPLES // ch)
        x = f.read(limit, dtype="float32", always_2d=True)
        if len(x) != limit or not np.isfinite(x).all():
            raise ValueError("Incomplete or non-finite samples")
        if limit < n:
            warnings.append("Prefix analysis only; duration from header")
        values = features(x, sr, profile, warnings)
        return dict(format=f.format, subtype=f.subtype, frames=n, sample_rate_hz=sr, channels=ch,
                    duration_s=n/sr, embedded=embedded, features=values, warnings=warnings,
                    partial=limit < n, profile=profile, analysis_version=VERSION)
