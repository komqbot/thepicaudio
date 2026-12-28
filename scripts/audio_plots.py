import os
import sys
from pathlib import Path

import numpy as np

os.environ.setdefault("MPLCONFIGDIR", str(Path(sys.prefix) / "mpl-cache"))
from matplotlib.figure import Figure


def render(folder, report, display):
    samples, envelope, (freq, power, image, step) = display
    def plot(name, xlabel, ylabel, draw):
        fig = Figure(figsize=(10, 4), layout="constrained")
        ax = fig.subplots()
        draw(ax)
        ax.set(title=name.replace("_", " ").title(), xlabel=xlabel, ylabel=ylabel)
        fig.savefig(folder / (name + ".png"), dpi=120)
        fig.clear()

    def waveform(ax):
        indices = np.arange(0, len(samples), (len(samples) + 1999) // 2000)
        time = indices / report["source"]["sample_rate_hz"]
        low = np.minimum.reduceat(samples.min(axis=1), indices)
        high = np.maximum.reduceat(samples.max(axis=1), indices)
        ax.vlines(time, low, high)
        ax.plot(time, high, linewidth=.5, marker=".", markersize=1)

    def spectrogram(ax):
        level = 10 * np.log10(np.maximum(image / max(image.max(), 1e-30), 1e-10))
        mesh = ax.imshow(level, origin="lower", aspect="auto", extent=(0, report["metrics"]["duration_s"],
                         0, freq[-1]), vmin=-100, vmax=0)
        ax.figure.colorbar(mesh, label="Relative dB")

    def stereo(ax):
        if samples.shape[1] < 2:
            ax.text(.5, .5, "Mono: no channel pair", ha="center")
        else:
            points = samples[::max(1, len(samples) // 20000)]
            ax.scatter(points[:, 0], points[:, 1], s=1, alpha=.3)
            ax.set_aspect("equal")

    bands = report["metrics"]["band_energy_fraction"]
    plot("waveform", "Time (s)", "Amplitude (FS)", waveform)
    plot("spectrum", "Frequency (Hz)", "Power fraction", lambda ax: ax.plot(freq, power))
    plot("spectrogram", "Time (s)", "Frequency (Hz)", spectrogram)
    stride = (len(envelope) + 1999) // 2000
    starts = np.arange(0, len(envelope), stride)
    plot("rms", "Time (s)", "Maximum block RMS (FS)",
         lambda ax: ax.plot(starts * report["parameters"]["block_frames"] /
                            report["source"]["sample_rate_hz"], np.maximum.reduceat(envelope, starts), ".-"))
    plot("bands", "Band (Hz)", "Power fraction", lambda ax: ax.bar(list(bands), list(bands.values())))
    plot("stereo", "Channel 1", "Channel 2", stereo)
