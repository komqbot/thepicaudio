"""Local audio environment smoke test."""
import importlib
import os
import platform
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory


def check_audio():
    import numpy as np
    import soundfile as sf
    from pedalboard import Gain, Pedalboard

    samples = np.linspace(-0.5, 0.5, 4800, dtype=np.float32)
    with TemporaryDirectory() as folder:
        path = Path(folder) / "probe.wav"
        sf.write(path, samples, 48000, subtype="FLOAT")
        data, rate = sf.read(path, dtype="float32")
        if rate != 48000:
            raise ValueError(f"Unexpected sample rate {rate}")
        np.testing.assert_array_equal(data, samples)
        print("WAV round trip OK")
        result = Pedalboard([Gain(gain_db=-6)])(data.copy(), rate)
        np.testing.assert_allclose(result, samples * 10 ** (-6 / 20), atol=1e-6)
        print("Pedalboard gain OK")


def check_ffmpeg():
    import imageio_ffmpeg

    exe = imageio_ffmpeg.get_ffmpeg_exe()
    output = subprocess.check_output([exe, "-version"], timeout=10)
    subprocess.run([exe, "-v", "error", "-f", "lavfi", "-i", "color=s=64x64:d=0.12",
                    "-f", "lavfi", "-i", "anullsrc=d=0.12", "-c:v", "libx264", "-c:a", "aac",
                    "-f", "null", "-"], timeout=20, check=True)
    print(exe, output.splitlines()[0].decode(errors="replace"))


def main():
    os.environ.setdefault("MPLCONFIGDIR", str(Path(sys.prefix) / "mpl-cache"))
    print("Python", platform.python_version(), sys.executable)
    failed = sys.version_info[:2] != (3, 12) or sys.prefix == sys.base_prefix
    if failed:
        print("Expected Python 3.12 in a virtual environment")
    for name in "numpy scipy soundfile pedalboard librosa matplotlib pytest pillow imageio_ffmpeg".split():
        try:
            importlib.import_module("PIL.Image" if name == "pillow" else name)
            print(name, version(name))
        except Exception as error:
            print(name, "FAILED", error)
            failed = True
    for check in (check_ffmpeg, check_audio):
        try:
            check()
        except Exception as error:
            print(check.__name__, "FAILED", error)
            failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
