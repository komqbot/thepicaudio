"""Decoded audio is always float32 [frame, channel]."""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess

import imageio_ffmpeg
import numpy as np
import soundfile as sf


def ffmpeg(*args, data=None):
    return subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-hide_banner", *args],
        input=data, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=True
    )


def read_audio(filename):
    path = Path(filename).resolve(strict=True)
    if not path.is_file() or not path.stat().st_size:
        raise ValueError("Expected a non-empty audio file")
    try:
        info = sf.info(path)
        samples, rate = sf.read(path, dtype="float32", always_2d=True)
        decoder = "soundfile"
        if info.format in ("WAV", "FLAC") and len(samples) != info.frames:
            raise ValueError("Incomplete audio")
    except sf.LibsndfileError:
        with TemporaryDirectory() as folder:
            wav = Path(folder) / "decoded.wav"
            try:
                ffmpeg("-v", "error", "-xerror", "-protocol_whitelist", "file",
                       "-format_whitelist", "mov,matroska,webm,wav,flac,ogg,mp3,aac,aiff,asf",
                       "-i", str(path), "-map", "0:a:0", "-c:a", "pcm_f32le", str(wav))
            except subprocess.CalledProcessError as exc:
                raise ValueError("Unsupported or damaged audio: " +
                                 exc.stderr.decode(errors="replace")[-400:]) from exc
            samples, rate = sf.read(wav, dtype="float32", always_2d=True)
        decoder = "ffmpeg"
        info = None
    if not len(samples) or not np.isfinite(samples).all():
        raise ValueError("Empty or non-finite audio")
    return samples, rate, dict(path=str(path), bytes=path.stat().st_size,
                               format=info.format if info else path.suffix.lower(),
                               subtype=info.subtype if info else None, decoder=decoder,
                               sample_rate_hz=rate, channels=samples.shape[1], frames=len(samples))


def write_wav(path, samples, rate):
    with open(path, "xb") as stream:
        sf.write(stream, samples, rate, format="WAV", subtype="FLOAT")
