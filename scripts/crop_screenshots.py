#!/usr/bin/env python3
"""Crop test screenshots to sensible aspect ratios for the README.

Reads full-page screenshots from tests/screenshots/ and writes cropped
versions to docs/screenshots/.  Each image is cropped from the top to a
target height (keeping the full width), so the nav bar and primary
content are preserved while long tables/scroll areas are trimmed.

Usage:
    uv run python scripts/crop_screenshots.py
"""

from pathlib import Path

from PIL import Image

REPO = Path(__file__).resolve().parent.parent
SRC_DIR = REPO / "tests" / "screenshots"
DST_DIR = REPO / "docs" / "screenshots"

# (source_filename, output_filename, max_height)
# max_height=None means keep the original dimensions.
CROPS = [
    ("rides_list.png", "rides_list.png", 900),
    ("privacy_ride_1000m.png", "ride_detail.png", None),
    ("year_summary.png", "year_summary.png", 900),
    ("calendar.png", "calendar.png", None),
    ("heatmap.png", "heatmap.png", None),
    ("privacy_similar_1000m.png", "similar_detail.png", 900),
    ("privacy_segment_1000m.png", "segment_detail.png", 900),
    ("correlations_scatter.png", "correlations_scatter.png", None),
]


def main() -> None:
    DST_DIR.mkdir(parents=True, exist_ok=True)

    for src_name, dst_name, max_h in CROPS:
        src = SRC_DIR / src_name
        if not src.exists():
            print(f"SKIP  {src_name} (not found)")
            continue

        img = Image.open(src)
        w, h = img.size

        if max_h is not None and h > max_h:
            img = img.crop((0, 0, w, max_h))
            tag = f"{w}x{h} -> {w}x{max_h}"
        else:
            tag = f"{w}x{h} (unchanged)"

        dst = DST_DIR / dst_name
        img.save(dst, optimize=True)
        print(f"  {dst_name:30s} {tag}")

    print(f"\nDone — cropped images in {DST_DIR}")


if __name__ == "__main__":
    main()
