"""Matching child (S46): does one photo show part of another?

Same limits as the reading child. Gets the new photo and a few earlier ones, and
writes for each how many points agree and how much larger they are.
"""

import json
import math
import runpy
import sys
from pathlib import Path
from typing import Any

SIDE = 1200
FEATURES = 2000
# Lowe's ratio: a point must fit one place clearly better than any other.
RATIO = 0.75
REACH = 12


def _points(path: str) -> tuple[Any, Any]:
    import cv2
    import numpy
    from PIL import Image

    with Image.open(path) as opened:
        image = opened.convert("L")
    image.thumbnail((SIDE, SIDE))
    return cv2.SIFT_create(FEATURES).detectAndCompute(numpy.asarray(image), None)  # type: ignore[attr-defined,no-any-return]


def _fits(one: Any, other: Any) -> set[tuple[int, int]]:
    import cv2

    pairs = cv2.BFMatcher().knnMatch(one, other, k=2)
    return {
        (pair[0].queryIdx, pair[0].trainIdx)
        for pair in pairs
        if len(pair) == 2 and pair[0].distance < RATIO * pair[1].distance
    }


def _compare(new: tuple[Any, Any], old: tuple[Any, Any]) -> tuple[int, float]:
    """Points that agree on one shift, turn and zoom; zoom above 1 is closer."""
    import cv2
    import numpy

    if new[1] is None or old[1] is None:
        return 0, 1.0
    back = _fits(old[1], new[1])
    both = [(a, b) for a, b in _fits(new[1], old[1]) if (b, a) in back]
    if len(both) < 10:
        return 0, 1.0
    here = numpy.float32([new[0][a].pt for a, _ in both])  # type: ignore[arg-type]
    there = numpy.float32([old[0][b].pt for _, b in both])  # type: ignore[arg-type]
    move, agree = cv2.estimateAffinePartial2D(  # type: ignore[call-overload]
        there, here, method=cv2.RANSAC, ransacReprojThreshold=REACH
    )
    if move is None:
        return 0, 1.0
    return int(agree.sum()), math.hypot(move[0, 0], move[1, 0])


def main(argv: list[str]) -> None:
    shared = runpy.run_path(str(Path(__file__).with_name("sandbox_ocr.py")))
    shared["apply_limits"]()
    sys.addaudithook(shared["refuse_network"])
    import cv2

    cv2.setNumThreads(1)
    output, new, *earlier = argv[1:]
    points = _points(new)
    results = [_compare(points, _points(path)) for path in earlier]
    Path(output).write_text(json.dumps(results), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv)
