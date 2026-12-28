"""Ordered operations over float32 (frames, channels)."""
import math

import numpy as np
import pedalboard as pb
from scipy import signal

from .audio_io import read_audio

OPERATIONS = {}


def number(default, low, high, unit="", kind="number"):
    return dict(type=kind, default=default, minimum=low, maximum=high, unit=unit)


def operation(name, **params):
    def register(fn):
        OPERATIONS[name] = (params, fn)
        return fn
    return register


def parameters(name, supplied):
    if name not in OPERATIONS or not isinstance(supplied, dict):
        raise ValueError(f"Unknown operation or invalid parameters: {name}")
    schema = OPERATIONS[name][0]
    if supplied.keys() - schema.keys():
        raise ValueError(f"Unexpected parameters for {name}: {supplied.keys() - schema.keys()}")
    values = {}
    for key, spec in schema.items():
        v = supplied.get(key, spec.get("default"))
        kind = spec["type"]
        if kind == "array":
            ok = isinstance(v, list) and 1 <= len(v) <= 32 and all(
                type(i) is int and 0 <= i < 32 for i in v)
        elif kind == "string":
            ok = isinstance(v, str) and bool(v)
        else:
            ok = (type(v) in (float, int) and (kind != "integer" or type(v) is int)
                  and spec["minimum"] <= v <= spec["maximum"])
        if not ok:
            raise ValueError(f"Invalid {name}.{key}: {v}")
        values[key] = v
    return values


def resampled(x, sr, target):
    divisor = math.gcd(sr, target)
    return signal.resample_poly(x, target // divisor, sr // divisor, axis=0)


def process(x, sr, steps, history, resolve_ir=None, *, load_ir=None):
    if x.ndim != 2 or not len(x) or not 1 <= x.shape[1] <= 32 or not np.isfinite(x).all():
        raise ValueError("Invalid input samples")
    if type(sr) is not int or not 8000 <= sr <= 192000:
        raise ValueError("Expected 8000..192000 Hz")
    for index, step in enumerate(steps):
        try:
            if not isinstance(step, dict) or set(step) - {"op", "params"}:
                raise ValueError("Expected op and optional params")
            name = step["op"]
            p = parameters(name, step.get("params", {}))
            record = dict(op=name, params=p)
            history.append(record)
            if name == "convolution":
                if resolve_ir is None:
                    raise ValueError("Convolution requires an IR resolver")
                ir_path = resolve_ir(p["ir"], record)
                if load_ir is None:
                    impulse, ir_rate, record["ir_source"] = read_audio(ir_path, memory_only=True)
                else:
                    impulse, ir_rate, record["ir_source"] = load_ir(ir_path)
                if not 8000 <= ir_rate <= 192000:
                    raise ValueError("IR rate outside 8000..192000 Hz")
                if impulse.shape[1] not in (1, x.shape[1]):
                    raise ValueError("IR must be mono or match channels")
                if ir_rate != sr:
                    impulse = resampled(impulse, ir_rate, sr)
                p = dict(p, ir=impulse)
            previous_channels = x.shape[1]
            x = np.ascontiguousarray(OPERATIONS[name][1](x, sr, **p), dtype=np.float32)
            if name not in ("mono", "stereo", "pan", "channel_map") and (
                    x.ndim != 2 or x.shape[1] != previous_channels):
                raise ValueError("Unexpected channel change")
            sr = p.get("sample_rate_hz", sr)
            if x.ndim != 2 or not len(x) or not np.isfinite(x).all():
                raise ValueError("Empty or non-finite result")
            record.update(frames=len(x), channels=x.shape[1], sample_rate_hz=sr,
                          peak=float(np.max(np.abs(x))))
        except Exception as error:
            raise ValueError(f"Step {index}: {error}") from error
    return x, sr


seconds = number(0, 0, 60, "s")
target = number(-1, -120, 0, "dBFS")


@operation("trim", start_s=number(0, 0, 86400, "s"), end_s=number(0, 0, 86400, "s"))
def trim(x, sr, start_s, end_s):
    a, b = round(start_s * sr), round(end_s * sr) if end_s else len(x)
    if not 0 <= a < b <= len(x):
        raise ValueError("Invalid trim interval")
    return x[a:b]


@operation("pad", before_s=seconds, after_s=seconds)
def pad(x, sr, before_s, after_s):
    return np.pad(x, ((round(before_s * sr), round(after_s * sr)), (0, 0)))


operation("reverse")(lambda x, sr: x[::-1])
operation("remove_dc_offset")(lambda x, sr: x - x.mean(axis=0, dtype=float))
operation("gain", db=number(0, -120, 60, "dB"))(lambda x, sr, db: x * 10 ** (db / 20))


def normalize(x, level, target_dbfs):
    if not level:
        raise ValueError("Cannot normalize silence")
    return x.astype(float) * (10 ** (target_dbfs / 20) / level)


@operation("peak_normalize", target_dbfs=target)
def peak_normalize(x, sr, target_dbfs):
    return normalize(x, np.max(np.abs(x)), target_dbfs)


@operation("rms_normalize", target_dbfs=number(-18, -120, 0, "dBFS"))
def rms_normalize(x, sr, target_dbfs):
    return normalize(x, np.sqrt(np.mean(np.square(x, dtype=float))), target_dbfs)


def fade(x, sr, duration_s, reverse):
    frames = round(duration_s * sr)
    if not 2 <= frames <= len(x):
        raise ValueError("Fade needs 2 frames through input length")
    y = x.copy()
    view = y[::-1] if reverse else y
    view[:frames] *= np.linspace(0, 1, frames)[:, None]
    return y


for direction in ("fade_in", "fade_out"):
    operation(direction, duration_s=number(.05, .00001, 3600, "s"))(
        lambda x, sr, duration_s, out=direction == "fade_out": fade(x, sr, duration_s, out))


@operation("resample", sample_rate_hz=number(48000, 8000, 192000, "Hz", "integer"))
def resample(x, sr, sample_rate_hz):
    return resampled(x, sr, sample_rate_hz)


def stretch(x, sr, factor=1, semitones=0):
    if x.shape[1] > 2 or len(x) < 2048:
        raise ValueError("Stretch/pitch needs mono or stereo and >=2048 frames")
    y = pb.time_stretch(np.ascontiguousarray(x.T), sr, stretch_factor=factor,
                        pitch_shift_in_semitones=semitones)
    return y.reshape(x.shape[1], -1).T


operation("pitch_shift", semitones=number(0, -24, 24, "semitones"))(stretch)
operation("time_stretch", factor=number(1, .25, 4, "speed ratio"))(stretch)


def butter(x, sr, cutoff, kind):
    sos = signal.butter(2, cutoff, btype=kind, fs=sr, output="sos")
    return signal.sosfilt(sos, x, axis=0)


hz = number(1000, 10, 95000, "Hz")
operation("low_pass", cutoff_hz=hz)(lambda x, sr, cutoff_hz: butter(x, sr, cutoff_hz, "lowpass"))
operation("high_pass", cutoff_hz=hz)(lambda x, sr, cutoff_hz: butter(x, sr, cutoff_hz, "highpass"))
operation("band_pass", low_hz=number(200, 10, 95000, "Hz"), high_hz=hz)(
    lambda x, sr, low_hz, high_hz: butter(x, sr, [low_hz, high_hz], "bandpass"))


def plugin(name, cls, **schema):
    def apply(x, sr, **kwargs):
        if x.shape[1] > 2 or len(x) < 3:
            raise ValueError("Plugin needs mono/stereo and >=3 frames")
        tail = kwargs.pop("tail_s", 0)
        if kwargs.get("cutoff_frequency_hz", 0) >= sr / 2:
            raise ValueError("Cutoff must be below Nyquist")
        if tail:
            x = np.pad(x, ((0, round(tail * sr)), (0, 0)))
        return cls(**kwargs)(np.ascontiguousarray(x.T), sr).T
    operation(name, **schema)(apply)


for key, cls in [("low_shelf", pb.LowShelfFilter), ("high_shelf", pb.HighShelfFilter),
                 ("peak_eq", pb.PeakFilter)]:
    plugin(key, cls, cutoff_frequency_hz=hz, gain_db=number(0, -24, 24, "dB"),
           q=number(.707, .1, 10))

release = number(100, 1, 5000, "ms")
for key, cls in [("compressor", pb.Compressor), ("noise_gate", pb.NoiseGate)]:
    plugin(key, cls, threshold_db=number(-24 if key == "compressor" else -60, -100, 0, "dB"),
           ratio=number(4, 1, 100), attack_ms=number(5, .1, 1000, "ms"), release_ms=release)
plugin("limiter", pb.Limiter, threshold_db=number(-1, -60, 0, "dB"), release_ms=release)
mix = number(.5, 0, 1)
plugin("reverb", pb.Reverb, room_size=mix, damping=mix, wet_level=number(.33, 0, 1),
       dry_level=number(.4, 0, 1), width=number(1, 0, 1), tail_s=seconds)
plugin("delay", pb.Delay, delay_seconds=number(.25, .001, 2, "s"),
       feedback=number(0, 0, .95), mix=mix, tail_s=seconds)
plugin("distortion", pb.Distortion, drive_db=number(12, 0, 48, "dB"))
plugin("bitcrush", pb.Bitcrush, bit_depth=number(8, 1, 24, "bits", "integer"))
for key, cls in [("chorus", pb.Chorus), ("phaser", pb.Phaser)]:
    plugin(key, cls, rate_hz=number(1, .01, 20, "Hz"), depth=mix, mix=mix,
           feedback=number(0, -.9, .9), tail_s=seconds)


@operation("convolution", ir=dict(type="string", required=True, unit="relative audio path"))
def convolution(x, sr, ir):
    return signal.oaconvolve(x, ir, axes=0)


@operation("saturation", drive_db=number(6, 0, 48, "dB"))
def saturation(x, sr, drive_db):
    return np.tanh(x * 10 ** (drive_db / 20))


@operation("tremolo", rate_hz=number(5, .01, 100, "Hz"), depth=mix)
def tremolo(x, sr, rate_hz, depth):
    phase = 2 * np.pi * rate_hz * np.arange(len(x)) / sr
    return x * (1 - depth * (.5 - .5 * np.cos(phase)))[:, None]


@operation("mono")
def mono(x, sr):
    return x.mean(axis=1, keepdims=True, dtype=float)


@operation("stereo")
def stereo(x, sr):
    if x.shape[1] > 2:
        raise ValueError("Map multichannel input first")
    return np.repeat(x, 2, axis=1) if x.shape[1] == 1 else x


@operation("pan", position=number(0, -1, 1))
def pan(x, sr, position):
    angle = (position + 1) * np.pi / 4
    return stereo(x, sr) * np.array([np.cos(angle), np.sin(angle)])


@operation("channel_map", indices=dict(type="array", required=True, minItems=1, maxItems=32,
                                       items=dict(type="integer", minimum=0, maximum=31)))
def channel_map(x, sr, indices):
    return x[:, indices]
