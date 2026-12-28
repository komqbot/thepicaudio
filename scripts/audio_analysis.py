"""Objective audio measurements. Time coordinates are seconds."""
import re
import subprocess

import numpy as np
from scipy.signal import find_peaks

from .audio_io import ffmpeg, read_audio


def loudness(x, rate, warnings):
    if x.shape[1] > 2:
        warnings.append("Unknown channel layout: loudness and true peak omitted")
        return None, None
    try:
        log = ffmpeg("-f", "f32le", "-ar", str(rate), "-ac", str(x.shape[1]),
                     "-i", "pipe:0", "-af", "ebur128=peak=true:framelog=verbose",
                     "-f", "null", "-", data=x.astype("<f4", copy=False).tobytes()).stderr.decode(errors="replace")
        summary = log.split("Summary:")[-1]
        level = float(re.search(r"I:\s+([\d.+-]+) LUFS", summary)[1])
        peak = float(re.search(r"Peak:\s+([\d.+-]+|-inf) dBFS", summary)[1])
        return (level if level > -70 and len(x) >= rate * .4 else None,
                peak if np.isfinite(peak) and x.any() else None)
    except (OSError, RuntimeError, subprocess.SubprocessError, TypeError, ValueError):
        warnings.append("FFmpeg ebur128 unavailable or unreadable")
        return None, None


def db(value):
    return float(20 * np.log10(value)) if value > 0 else None


def spectrum(x, rate, *, display=True):
    size = 2048
    hop = size // 2
    window = np.hanning(size)
    count = 1 + max(0, (len(x) - size + hop - 1) // hop)
    width = (count + 999) // 1000
    image = np.zeros((size // 2 + 1, (count + width - 1) // width)) if display else None
    total = np.zeros(size // 2 + 1)
    flux = np.zeros(count)
    previous = 0
    for i in range(count):
        frame = x[i * hop:i * hop + size]
        weights = window
        if len(frame) < size:
            weights = np.hanning(len(frame)) if len(frame) >= 4 else np.ones(len(frame))
        fft = np.fft.rfft(frame * weights[:, None], n=size, axis=0)
        power = np.mean(abs(fft) ** 2, axis=1) / np.sum(weights ** 2)
        power[1:-1] *= 2
        total += power
        if display:
            column = image[:, i // width]
            np.maximum(column, power, out=column)
        magnitude = np.sqrt(power)
        flux[i] = np.maximum(magnitude - previous, 0).sum()
        previous = magnitude
    freq = np.fft.rfftfreq(size, 1 / rate)
    prob = total / total.sum() if total.any() else total
    edges = [0, 60, 250, 500, 2000, 4000, 6000, np.inf]
    bands = {f"{lo}-{hi}": float(prob[(freq >= lo) & (freq < hi)].sum())
             for lo, hi in zip(edges, edges[1:]) if lo <= rate / 2}
    peaks = find_peaks(prob, height=prob.max() * .001)[0]
    top = sorted(peaks, key=prob.take, reverse=True)[:5]
    flux[0] = 0
    attacks = find_peaks(flux, height=max(np.median(flux) * 3, flux.max() * .15),
                         distance=max(1, .05 * rate / hop))[0]
    metrics = dict(band_energy_fraction=bands, dominant_hz=freq[top].tolist(),
                   centroid_hz=float(freq @ prob) if total.any() else None,
                   rolloff85_hz=float(freq[np.searchsorted(prob.cumsum(), .85)]) if total.any() else None,
                   flatness=float(np.exp(np.log(prob).mean()) * len(prob)) if prob.all() else
                   (0 if total.any() else None))
    return metrics, (attacks * hop / rate).tolist(), (freq, prob, image, width * hop / rate)


def block_rms(x, rate):
    block = max(1, round(.01 * rate))
    starts = np.arange(0, len(x), block)
    energy = np.add.reduceat(np.mean(np.square(x, dtype=float), axis=1), starts)
    return block, np.sqrt(energy / np.diff(np.r_[starts, len(x)]))


def stereo_correlation(x):
    if x.shape[1] >= 2 and len(x) > 1 and np.all(np.ptp(x[:, :2], axis=0)):
        return float(np.corrcoef(x[:, :2].T)[0, 1])
    return None


def analyze(path):
    x, rate, source = read_audio(path)
    return analyze_samples(x, rate, source)


def analyze_samples(x, rate, source):
    warnings = []
    n, channels = x.shape
    peak = float(np.max(np.abs(x)))
    rms = float(np.sqrt(np.mean(np.square(x, dtype=float))))
    clips = np.count_nonzero(abs(x) >= 1, axis=0)
    if clips.any():
        warnings.append("Samples at or above full scale")
    block, envelope = block_rms(x, rate)
    boundaries = np.flatnonzero(np.diff(np.r_[False, envelope <= .001, False]))
    silence = [[a * block / rate, min(b * block, n) / rate]
               for a, b in boundaries.reshape(-1, 2)]
    correlation = stereo_correlation(x)
    level, true_peak = loudness(x, rate, warnings)
    spectral, onsets, display = spectrum(x, rate)
    if spectral["centroid_hz"] is None:
        warnings.append("No windowed energy: band zeros and empty peaks are placeholders")
    if n < 2048:
        warnings.append("Short input: zero padding does not improve frequency resolution")
    metrics = dict(duration_s=n / rate, sample_peak=peak, sample_peak_dbfs=db(peak),
                   rms=rms, rms_dbfs=db(rms), crest_db=db(peak / rms) if rms else None,
                   integrated_lufs=level, true_peak_dbtp=true_peak,
                   dc_offset=x.mean(axis=0, dtype=float).tolist(),
                   clipping_samples=clips.tolist(), stereo_correlation=correlation,
                   loop_jump=(x[0].astype(float) - x[-1]).tolist(), **spectral)
    report = dict(schema_version="1.0", source=source,
                  parameters=dict(fft_size=2048, hop=1024, silence_dbfs=-60,
                                  block_frames=block, loudness_filter="ffmpeg ebur128 peak=true"),
                  metrics=metrics, events=dict(silence_s=silence, onsets_s=onsets),
                  warnings=warnings, limitations=["Sample threshold cannot prove clipping",
                  "Onsets are estimates", "Boundary jump alone cannot establish loop quality",
                  "No listening assessment", "See references/audio_analysis.md for conditions"])
    return report, (x, envelope, display)
