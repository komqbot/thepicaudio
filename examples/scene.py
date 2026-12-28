"""Generate a three-second geometric timing fixture with a flash at 1 s."""
from pathlib import Path
import subprocess

import imageio_ffmpeg

if __name__ == "__main__":
    dest = Path("outputs/gate.mp4")
    dest.parent.mkdir(exist_ok=True)
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-n", "-v", "error",
                    "-f", "lavfi", "-i", "color=c=0x122231:s=640x360:r=30:d=3",
                    "-vf", "drawbox=x=320:y=60:w=16:h=240:c=white:t=fill,"
                    "drawbox=x=190:y=145:w=130:h=70:c=orange:t=fill:enable='gte(n,30)'",
                    "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(dest)], check=True)
    print(dest)
