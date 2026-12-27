"""Produce the 60-second defense cut with the four revised 1080p Blender inserts."""
from pathlib import Path
import math
import random
import struct
import subprocess
import wave

from imageio_ffmpeg import get_ffmpeg_exe


ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "Process/VisualPolish"
MEDIA = ROOT / "Media"
FPS = 24
SECONDS = 60
SAMPLE_RATE = 48000


def ambience(path):
    noise = random.Random(20261123)
    slow = fast = 0.0
    with wave.open(str(path), "wb") as output:
        output.setparams((2, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
        for second in range(SECONDS):
            buf = bytearray()
            for index in range(SAMPLE_RATE):
                t = second + index / SAMPLE_RATE
                white = noise.uniform(-1, 1)
                slow += .0025 * (white - slow)
                fast += .062 * (white - fast)
                envelope = min(1, t / 1.4, (SECONDS - t) / 1.3)
                water = .07 * fast * (.76 + .24 * math.sin(t * 1.6))
                wind = .16 * slow
                buf += struct.pack("<hh", int((wind + water) * 22000 * envelope),
                                   int((wind + .85 * water) * 22000 * envelope))
            output.writeframesraw(buf)


ffmpeg = get_ffmpeg_exe()
command = [ffmpeg, "-hide_banner", "-nostdin", "-y", "-loop", "1", "-framerate", "24",
           "-t", "3", "-i", str(MEDIA / "Controls.png")]
for name, start in (("river", 37), ("pelican", 265), ("armillary", 745), ("nautilus", 963)):
    directory = WORK / "cinematic-final" / name
    assert len(list(directory.glob("frame_*.png"))) == 48, name
    command += ["-framerate", "24", "-start_number", str(start), "-i", str(directory / "frame_%04d.png")]

# The archived Unity recording provides the full interaction coverage at stable resolution.
# The opening control sheet and four cinematic inserts come from the revised project.
original = MEDIA / "walkthrough.mp4"
command += ["-i", str(original)]
runtime = WORK / "runtime-final"
fresh_frames = [runtime / f"frame_{index:05d}.png" for index in range(84, 120)]
fresh = all(frame.is_file() and frame.stat().st_size > 100_000 for frame in fresh_frames)
if fresh:
    command += ["-framerate", "24", "-start_number", "84", "-i", str(runtime / "frame_%05d.png")]
sound = WORK / "walkthrough-ambience.wav"
ambience(sound)
command += ["-i", str(sound)]

normalize = "fps=24,scale=1920:1080,setsar=1,format=yuv420p,setpts=PTS-STARTPTS"
filters = [f"[{i}:v]trim=end_frame={72 if i == 0 else 48},{normalize}[v{i}]" for i in range(5)]
filters += ["[5:v]split=5[s0][s1][s2][s3][s4]"]
for i, (start, end) in enumerate(((1.5 if fresh else 0, 12), (12, 17), (21, 34), (36, 48), (89, 96))):
    filters.append(f"[s{i}]trim=start={start}:end={end},{normalize}[v{i + 5}]")
order = list(range(10))
if fresh:
    filters.append(f"[6:v]trim=end_frame=36,{normalize}[v10]")
    order.insert(5, 10)
filters.append("".join(f"[v{i}]" for i in order)
               + f"concat=n={len(order)}:v=1:a=0,setpts=N/(24*TB),fps=24,tpad=stop_mode=clone:stop_duration=1[video]")
target = MEDIA / "PolishedWalkthrough.mp4"
temporary = target.with_name("PolishedWalkthrough-encoding.mp4")
command += ["-filter_complex_threads", "2", "-filter_complex", ";".join(filters), "-map", "[video]",
            "-map", f"{7 if fresh else 6}:a:0", "-t", str(SECONDS), "-r", "24", "-fps_mode", "cfr",
            "-video_track_timescale", "24000", "-c:v", "libx264", "-preset", "fast",
            "-b:v", "8M", "-minrate", "8M", "-maxrate", "8M", "-bufsize", "12M",
            "-x264-params", "nal-hrd=cbr", "-pix_fmt", "yuv420p", "-threads", "4",
            "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(temporary)]
subprocess.run(command, check=True)
verification = subprocess.run([ffmpeg, "-hide_banner", "-i", str(temporary), "-map", "0:v:0",
                              "-map", "0:a:0", "-f", "null", "-"], check=True, capture_output=True, text=True)
(WORK / "walkthrough-decode.txt").write_text(verification.stderr, encoding="utf-8")
assert "1920x1080" in verification.stderr and "Duration: 00:01:00.00" in verification.stderr
temporary.replace(target)
