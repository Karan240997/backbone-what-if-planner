"""Build a captioned H.264 walkthrough from verified browser screenshots."""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw, ImageFont


def make_video(frames: Path, destination: Path, font_directory: Path) -> None:
    cards = json.loads((frames / "frames.json").read_text(encoding="utf-8"))
    regular = ImageFont.truetype(str(font_directory / "DejaVuSans.ttf"), 19)
    bold = ImageFont.truetype(str(font_directory / "DejaVuSans-Bold.ttf"), 24)
    small = ImageFont.truetype(str(font_directory / "DejaVuSans.ttf"), 16)
    with TemporaryDirectory(prefix="backbone-video-") as scratch:
        root = Path(scratch)
        playlist = ["ffconcat version 1.0"]
        for index, card in enumerate(cards, start=1):
            screenshot = Image.open(card["file"]).convert("RGB")
            width, height = screenshot.size
            panel = Image.new("RGB", (width, height + 118), "#101c2e")
            panel.paste(screenshot, (0, 0))
            draw = ImageDraw.Draw(panel)
            progress = round(width * index / len(cards))
            draw.rectangle((0, height, progress, height + 4), fill="#58cfbb")
            draw.text((28, height + 20), card["title"], font=bold, fill="#eef6fc")
            draw.text((28, height + 59), card["caption"], font=regular, fill="#bfcfe0")
            draw.text(
                (width - 26, height + 22),
                f"{index:02} / {len(cards):02}",
                font=small,
                fill="#7f9cbc",
                anchor="ra",
            )
            frame = root / f"card-{index:02}.png"
            panel.save(frame)
            playlist.extend([f"file '{frame}'", f"duration {card['seconds']}"])
        playlist.append(f"file '{frame}'")
        index_file = root / "steps.ffconcat"
        index_file.write_text("\n".join(playlist) + "\n", encoding="utf-8")
        in_progress = destination.with_suffix(".in-progress.mp4")
        subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "warning",
                "-y",
                "-safe",
                "0",
                "-filter_threads",
                "1",
                "-threads",
                "1",
                "-f",
                "concat",
                "-i",
                str(index_file),
                "-vf",
                "fps=8,scale=1280:-2",
                "-c:v",
                "libx264",
                "-threads",
                "2",
                "-crf",
                "23",
                "-preset",
                "ultrafast",
                "-tune",
                "stillimage",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(in_progress),
            ],
            check=True,
        )
        subprocess.run(
            ["ffmpeg", "-v", "error", "-threads", "1", "-i", str(in_progress), "-f", "null", "-"],
            check=True,
        )
        in_progress.replace(destination)
    print(f"Verified {destination.name} ({destination.stat().st_size:,} bytes)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frames", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--font-directory", type=Path, default=Path("/usr/share/fonts/truetype/dejavu"))
    args = parser.parse_args()
    make_video(args.frames, args.destination, args.font_directory)


if __name__ == "__main__":
    main()
