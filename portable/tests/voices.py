"""Synthesize the optional replay fixtures locally using FFmpeg's flite filter."""
from argparse import ArgumentParser
from pathlib import Path
import subprocess

LINES = {
    "voice": ("rms", "please implement the retry policy and run the tests"),
    "follow": ("rms", "show how many seconds each job has to wait"),
    "line": ("rms", "move this arrow to the right"),
    "return": ("rms", "show me the way back to the worker"),
    "dialogue/late-ask": ("slt", "what happens when the first one fails"),
    "dialogue/late-clarify": ("slt", "the second one should work. fix it and run the tests"),
    "dialogue/undo-ask": ("slt", "what if the same message comes back twice"),
    "dialogue/undo-clarify": ("slt", "just once. fix it and run the tests"),
}


def generate(out):
    out.mkdir(mode=0o700, exist_ok=False)
    (out / "dialogue").mkdir()
    for name, (voice, text) in LINES.items():
        # The simulated Android recorder uses a compressed clip. With a
        # 230 ms lead, it repeatedly recognizes "job" as "John" in this WAV.
        lead = 160 if name == "follow" else 230
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
            f"flite=text={text}:voice={voice}", "-ar", "24000",
            "-af", f"adelay={lead}:all=1,apad=pad_dur=0.18", out / (name + ".wav"),
        ], check=True)
        print(name, "→", text)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("new_directory", type=Path)
    generate(parser.parse_args().new_directory)
