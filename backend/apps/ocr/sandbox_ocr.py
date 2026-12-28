"""OCR child (S46): applies limits, then reads one photo.

Runs as a standalone script with a minimal environment: no Django, settings or
secrets. Writes what it read as JSON; the parent treats that as untrusted.
"""

import json
import math
import os
import resource
import sys
from pathlib import Path
from statistics import median
from typing import Any

MB = 1024 * 1024
# Private memory the libraries reserve; about a quarter of it is ever used.
DATA_BYTES = 2560 * MB
CPU_SECONDS = int(os.environ.get("OCR_CPU_SECONDS", "180"))
OUTPUT_BYTES = 4 * MB

# Memory grows with the size of what is searched at once, so a photo is read in
# two overlapping halves. Small text needs the full 1,600 px.
MAX_SIDE = 1600
SPLIT_ABOVE = 900
OVERLAP = 160

Box = dict[str, Any]


def apply_limits() -> None:
    os.nice(19)  # Web requests come first.
    for limit, value in (
        (resource.RLIMIT_DATA, DATA_BYTES),
        (resource.RLIMIT_CPU, CPU_SECONDS),
        (resource.RLIMIT_FSIZE, OUTPUT_BYTES),
        (resource.RLIMIT_CORE, 0),
    ):
        resource.setrlimit(limit, (value, value))
    # When the container runs out of memory, this goes first, not the web server.
    try:
        Path("/proc/self/oom_score_adj").write_text("1000", encoding="ascii")
    except OSError:
        pass


def refuse_network(event: str, _args: Any) -> None:
    """Audit hook: cannot be removed again, whatever a library tries."""
    if event in ("socket.connect", "socket.getaddrinfo", "socket.sendto"):
        raise OSError("the photo reader has no network")


def _engine() -> Any:
    import rapidocr

    models = Path(rapidocr.__file__).parent / "models"
    return rapidocr.RapidOCR(
        params={
            "Global.log_level": "critical",
            "Global.use_cls": False,
            "Global.max_side_len": MAX_SIDE,
            "Det.limit_type": "max",
            "Det.limit_side_len": MAX_SIDE,
            # Named files: without them the library may try to download.
            "Det.model_path": str(models / "PP-OCRv6_det_small.onnx"),
            "Rec.model_path": str(models / "PP-OCRv6_rec_small.onnx"),
            # One thread and no batches: the app shares its container.
            "Rec.rec_batch_num": 1,
            "EngineConfig.onnxruntime.intra_op_num_threads": 1,
            "EngineConfig.onnxruntime.inter_op_num_threads": 1,
        }
    )


def _halves(height: int) -> list[tuple[int, int]]:
    """Top and bottom, never left and right: that would cut long lines in two."""
    if height <= SPLIT_ABOVE:
        return [(0, height)]
    middle = height // 2
    return [(0, middle + OVERLAP // 2), (middle - OVERLAP // 2, height)]


def _read(engine: Any, image: Any) -> list[Box]:
    """Every line of text; positions count from the middle of the photo."""
    import numpy

    found: list[Box] = []
    width, height = image.size
    for top, bottom in _halves(height):
        part = numpy.asarray(image.crop((0, top, width, bottom)))[:, :, ::-1]
        result = engine(part)
        if result.boxes is None:
            continue
        for corners, text, score in zip(result.boxes, result.txts, result.scores, strict=True):
            a, b, c, d = ((float(x), float(y) + top) for x, y in corners)
            # Cut off by the edge of the photo: "€154" may have been €1549.
            if min(a[0], d[0]) < 3 or max(b[0], c[0]) > width - 3:
                continue
            found.append(
                {
                    "text": text,
                    "score": float(score),
                    "x": (a[0] + b[0] + c[0] + d[0] - 2 * width) / 4,
                    "y": (a[1] + b[1] + c[1] + d[1] - 2 * height) / 4,
                    "w": (math.dist(a, b) + math.dist(d, c)) / 2,
                    "h": (math.dist(a, d) + math.dist(b, c)) / 2,
                    "angle": math.atan2(b[1] - a[1], b[0] - a[0]),
                    "cut": (top > 0 and min(a[1], b[1]) < top + 5)
                    or (bottom < height and max(c[1], d[1]) > bottom - 5),
                }
            )
    return found


def _same_place(one: Box, other: Box) -> bool:
    across = min(one["x"] + one["w"] / 2, other["x"] + other["w"] / 2) - max(
        one["x"] - one["w"] / 2, other["x"] - other["w"] / 2
    )
    return bool(
        across > 0.5 * min(one["w"], other["w"])
        and abs(one["y"] - other["y"]) < 0.5 * max(one["h"], other["h"])
    )


def _without_doubles(boxes: list[Box]) -> list[Box]:
    """Text in the overlap is read twice; keep the reading that is whole."""
    kept: list[Box] = []
    for box in sorted(boxes, key=lambda item: (item["cut"], -item["w"])):
        if not any(_same_place(box, other) for other in kept):
            kept.append(box)
    return kept


def _level(boxes: list[Box]) -> None:
    """Turns the positions so that a tilted label reads as if it hung straight."""
    wide = [box["angle"] for box in boxes if box["w"] > 2 * box["h"]]
    if not wide:
        return
    turn = -median(wide)
    for box in boxes:
        x, y = box["x"], box["y"]
        box["x"] = x * math.cos(turn) - y * math.sin(turn)
        box["y"] = x * math.sin(turn) + y * math.cos(turn)


def main(argv: list[str]) -> None:
    apply_limits()
    sys.addaudithook(refuse_network)
    from PIL import Image

    with Image.open(argv[2]) as opened:
        image = opened.convert("RGB")
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    boxes = _read(_engine(), image)
    _level(boxes)
    boxes = _without_doubles(boxes)
    fields = ("text", "score", "x", "y", "w", "h")
    Path(argv[1]).write_text(
        json.dumps([{name: box[name] for name in fields} for box in boxes]), encoding="utf-8"
    )


if __name__ == "__main__":
    main(sys.argv)
