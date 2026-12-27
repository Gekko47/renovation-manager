"""OCR child (S46): applies limits, then becomes Tesseract.

Runs as a standalone script with a minimal environment: no Django, settings or
secrets. ``exec`` keeps the limits, and leaves no Python around the decoder.
"""

import os
import resource
import sys

MB = 1024 * 1024
MEMORY_BYTES = 384 * MB
CPU_SECONDS = 15
OUTPUT_BYTES = 4 * MB


def main(argv: list[str]) -> None:
    image, output_base = argv[1], argv[2]
    for limit, value in (
        (resource.RLIMIT_AS, MEMORY_BYTES),
        (resource.RLIMIT_CPU, CPU_SECONDS),
        (resource.RLIMIT_FSIZE, OUTPUT_BYTES),
        (resource.RLIMIT_CORE, 0),
    ):
        resource.setrlimit(limit, (value, value))
    # Sparse text (11): labels are loose lines, not a page. Output is TSV.
    os.execvp(
        "tesseract",
        ["tesseract", image, output_base, "-l", "eng", "--psm", "11", "tsv"],
    )


if __name__ == "__main__":
    main(sys.argv)
