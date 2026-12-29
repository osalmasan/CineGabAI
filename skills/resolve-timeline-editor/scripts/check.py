"""Map same-rate source frames to relative record frames, exclusive ends."""
import csv
import sys

def check(path, target):
    cursor = 0
    sources = {}
    cuts = []
    with open(path, newline="", encoding="utf-8-sig") as source:
        rows = csv.reader(source, strict=True)
        if next(rows, None) != ["id", "frames", "in", "out"]:
            raise ValueError("expected id,frames,in,out")
        for row in rows:
            key, *values = row
            length, start, end = map(int, values)
            if not key.strip() or not 0 <= start < end <= length:
                raise ValueError(f"invalid source range at line {rows.line_num}")
            if sources.setdefault(key, length) != length:
                raise ValueError(f"inconsistent source length for {key}")
            cuts.append((key, cursor, cursor + end - start))
            cursor += end - start
    if cursor != target or not cuts:
        raise ValueError(f"expected {target} frames, found {cursor}")
    for cut in cuts:
        print(*cut)

if __name__ == "__main__":
    try:
        check(sys.argv[1], int(sys.argv[2]))
    except (IndexError, OSError, ValueError, csv.Error) as error:
        sys.exit(f"check.py EDIT.csv TARGET_FRAMES — {error}")
