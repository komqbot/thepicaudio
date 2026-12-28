"""Finite, sample-clocked generators. Frequencies are Hz, phase is radians."""
import math

import numpy as np
from scipy import signal

from .audio_processing import number

OSC = ("sine", "triangle", "sawtooth", "square", "pulse")
NOISE = ("white_noise", "pink_noise", "brown_noise")
SWEEP = ("linear_sweep", "exponential_sweep")
GENERATORS = (*OSC, *NOISE, "impulse", "pulse_train", *SWEEP)
MODES = ("am", "fm", "pm", "ring")
CURVES = ("linear", "exponential", "smooth", "step")


def bounded(value, low, high):
    if type(value) not in (float, int) or not low <= value <= high:
        raise ValueError(f"Expected number in [{low}, {high}]")
    return value


def integer(value, low, high):
    if type(value) is not int:
        raise ValueError("Expected integer")
    return bounded(value, low, high)


def fields(obj, allowed, required=()):
    if not isinstance(obj, dict) or set(obj) - set(allowed) or not set(required) <= obj.keys():
        raise ValueError(f"Expected keys from {list(allowed)}, required {list(required)}")


def describe(name):
    if name not in GENERATORS:
        raise ValueError(f"Unknown generator: {name}")
    params = {"amplitude": number(1, 0, 4, "linear")}
    automated = ["amplitude"]
    if name in OSC or name == "pulse_train":
        params["frequency_hz"] = number(440, .01, 95000, "Hz")
        automated.append("frequency_hz")
    if name in OSC or name in SWEEP or name == "pulse_train":
        params["phase_rad"] = number(0, -100, 100, "rad")
    if name in SWEEP:
        params.update(start_hz=number(100, .01, 95000, "Hz"),
                      end_hz=number(3000, .01, 95000, "Hz"))
    if name == "pulse":
        params["width"] = number(.5, .01, .99)
        automated.append("width")
    if name in OSC[1:]:
        params["quality"] = dict(enum=["limited", "naive"], default="limited")
    if name == "impulse":
        params["at_s"] = number(0, 0, 30, "s")
    if name in OSC:
        params.update(voices=number(1, 1, 8, "", "integer"), detune_cents=number(0, 0, 100, "cent"))
    modulation = {}
    if name in OSC or name in SWEEP:
        for mode, (default, maximum, unit) in zip(
                MODES, [(.5, 1, "ratio"), (50, 95000, "Hz"), (1, 100, "rad"), (1, 1, "mix")]):
            modulation[mode] = dict(rate_hz=number(5, .01, 95000, "Hz"),
                                    depth=number(default, 0, maximum, unit))
    adsr = {key: {"minimum": 0, "maximum": 1 if key == "sustain" else "duration_s"}
            for key in ("attack_s", "decay_s", "sustain", "release_s")}
    return dict(generator=name, params=params, automatable=automated, modulation=modulation,
                automation=dict(points=["seconds", "value", "optional outgoing interpolation"],
                                max_points=128, default="linear", exponential_positive=True),
                adsr=adsr, post_automation=["gain.db"],
                modulation_automation=["rate_hz", "depth"] if modulation else [],
                curves=list(CURVES), envelopes=["adsr", "points"], nyquist_exclusive=True)


def curve(value, time, duration, low, high):
    if not isinstance(value, dict):
        return bounded(value, low, high)
    fields(value, ["points", "interpolation"], ["points"])
    points = value["points"]
    kind = value.get("interpolation", "linear")
    if kind not in CURVES or not isinstance(points, list) or not 1 <= len(points) <= 128:
        raise ValueError("Invalid curve")
    times, levels, modes = [], [], []
    for point in points:
        if not isinstance(point, list) or len(point) not in (2, 3):
            raise ValueError("Expected [seconds, value, optional outgoing mode]")
        t = bounded(point[0], 0, duration)
        if times and t <= times[-1]:
            raise ValueError("Curve times must increase")
        mode = point[2] if len(point) == 3 else kind
        if mode not in CURVES:
            raise ValueError("Invalid interpolation")
        times.append(t)
        levels.append(bounded(point[1], low, high))
        modes.append(mode)
    out = np.full(len(time), levels[0], dtype=float)
    for i, mode in enumerate(modes[:-1]):
        a, b = times[i:i + 2]
        left, right = levels[i:i + 2]
        lo, hi = np.searchsorted(time, [a, b])
        f = (time[lo:hi] - a) / (b - a)
        if mode == "exponential":
            if min(left, right) <= 0:
                raise ValueError("Exponential endpoints must be positive")
            out[lo:hi] = np.exp(np.log(left) * (1 - f) + np.log(right) * f)
        elif mode == "step":
            out[lo:hi] = left
        else:
            if mode == "smooth":
                f = f * f * (3 - 2 * f)
            out[lo:hi] = left + (right - left) * f
    out[np.searchsorted(time, times[-1]):] = levels[-1]
    return out


def envelope(spec, time, duration):
    if isinstance(spec, dict) and "adsr" in spec:
        fields(spec, ["adsr"])
        names = ["attack_s", "decay_s", "sustain", "release_s"]
        p = spec["adsr"]
        fields(p, names, names)
        a, d, s, r = [bounded(p[key], 0, 1 if key == "sustain" else duration) for key in names]
        if a + d + r > duration + 1e-12:
            raise ValueError("ADSR exceeds duration")
        y = np.full(len(time), s, dtype=float)
        if a:
            mask = time < a
            y[mask] = time[mask] / a
        if d:
            mask = (time >= a) & (time < a + d)
            y[mask] = 1 + (s - 1) * (time[mask] - a) / d
        if r:
            mask = time >= duration - r
            y[mask] = s * (duration - time[mask]) / r
            y[-1] = 0
        return y
    return curve(spec, time, duration, 0, 1)


def phase(hz, rate, initial, n):
    # Sample n uses the integral of intervals [0, n).
    if np.ndim(hz) == 0:
        return initial + np.arange(n) * (2 * np.pi * hz / rate)
    result = np.empty(n)
    result[0] = 0
    np.cumsum(hz[:-1], dtype=float, out=result[1:])
    return initial + result * (2 * np.pi / rate)


def waveform(name, angle, width, harmonics):
    if name == "sine":
        return np.sin(angle)
    if not harmonics:
        if name == "triangle":
            return signal.sawtooth(angle, .5)
        if name == "sawtooth":
            return signal.sawtooth(angle)
        return signal.square(angle, duty=width)
    # Fourier series truncated below Nyquist, with a fixed count per voice.
    out = np.zeros_like(angle)
    if name == "pulse":
        out += 2 * width - 1
    for k in range(1, harmonics + 1):
        if name == "triangle" and k % 2:
            out -= 8 / (np.pi * k) ** 2 * np.cos(k * angle)
        elif name == "sawtooth":
            out -= 2 / (np.pi * k) * np.sin(k * angle)
        elif name == "square" and k % 2:
            out += 4 / (np.pi * k) * np.sin(k * angle)
        elif name == "pulse":
            offset = k * np.pi * width
            out += 4 / (np.pi * k) * np.sin(offset) * np.cos(k * angle - offset)
    return out


def noise(name, rng, n):
    x = rng.standard_normal(n)
    if name != "white_noise":
        freq = np.fft.rfftfreq(n)
        bins = np.fft.rfft(x)
        bins[0] = 0
        bins[1:] *= freq[1:] ** (-.5 if name == "pink_noise" else -1)
        x = np.fft.irfft(bins, n)
    return x / np.std(x)


def resolve(schema, supplied, time, duration, automated):
    fields(supplied, schema)
    params = {k: supplied.get(k, v["default"]) for k, v in schema.items()}
    values = {}
    for key, spec in schema.items():
        v = params[key]
        if "enum" in spec:
            if v not in spec["enum"]:
                raise ValueError(f"Unknown {key}")
        elif key in automated:
            v = curve(v, time, duration, spec["minimum"], spec["maximum"])
        elif spec["type"] == "integer":
            integer(v, spec["minimum"], spec["maximum"])
        else:
            bounded(v, spec["minimum"], spec["maximum"])
        values[key] = v
    return params, values


def render_layer(layer, time, duration, rate, rng, record, budget):
    fields(layer, ["generator", "params", "envelope", "modulation"], ["generator"])
    name = layer["generator"]
    schema = describe(name)
    record["params"], p = resolve(schema["params"], layer.get("params", {}), time,
                                  duration, schema["automatable"])
    n = len(time)
    gain = p["amplitude"]
    if "envelope" in layer:
        record["envelope"] = layer["envelope"]
        gain = gain * envelope(layer["envelope"], time, duration)
    fm = pm = 0
    if "modulation" in layer:
        mod = layer["modulation"]
        fields(mod, ["mode", "rate_hz", "depth"], ["mode"])
        mode = mod["mode"]
        if mode not in schema["modulation"]:
            raise ValueError("Unsupported modulation")
        actual, m = resolve(schema["modulation"][mode], {k:v for k,v in mod.items() if k != "mode"},
                            time, duration, ["rate_hz", "depth"])
        record["modulation"] = dict(mode=mode, **actual)
        if np.max(m["rate_hz"]) >= rate / 2:
            raise ValueError("Modulation exceeds Nyquist")
        modulator = np.sin(phase(m["rate_hz"], rate, 0, n))
        if mode == "am":
            gain = gain * (1 + m["depth"] * modulator)
        elif mode == "ring":
            gain = gain * (1 - m["depth"] + m["depth"] * modulator)
        elif mode == "fm":
            fm = m["depth"] * modulator
        else:
            pm = m["depth"] * modulator
    if name in NOISE:
        return gain * noise(name, rng, n)
    if name == "impulse":
        index = round(p["at_s"] * rate)
        if index >= n:
            raise ValueError("Impulse outside render")
        x = np.zeros(n)
        x[index] = 1
        return gain * x
    if name in SWEEP:
        method = "linear" if name == "linear_sweep" else "exponential"
        freq = curve({"points": [[0, p["start_hz"]], [duration, p["end_hz"]]],
                      "interpolation": method}, time, duration, .01, rate / 2)
        name = "sine"
    else:
        freq = p["frequency_hz"]
    voices = p.get("voices", 1)
    offsets = np.linspace(-1, 1, voices) * p["detune_cents"] if voices > 1 else [0]
    record["voices"] = []
    out = np.zeros(n)
    for cents in offsets:
        hz = freq * 2 ** (float(cents) / 1200) + fm
        maximum = float(np.max(hz))
        if np.min(hz) <= 0 or maximum >= rate / 2:
            raise ValueError("Instantaneous frequency outside (0, Nyquist)")
        angle = phase(hz, rate, p["phase_rad"], n) + pm
        if name == "pulse_train":
            ticks = np.floor(angle / (2 * np.pi) + 1e-10)
            out[1:] = np.diff(ticks)
            out[0] = float(abs(np.sin(angle[0] / 2)) < 1e-10)
            break
        count = 0
        if p.get("quality") == "limited":
            count = min(128, math.ceil(rate / (2 * maximum)) - 1)
        budget[0] -= n * max(1, count)
        if budget[0] < 0:
            raise ValueError("Harmonic work budget exceeded")
        record["voices"].append(dict(cents=float(cents), harmonics=count, max_hz=maximum))
        out += waveform(name, angle, p.get("width", .5), count)
    return gain * (out / voices)
