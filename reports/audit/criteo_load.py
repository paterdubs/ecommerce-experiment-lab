"""Stream the raw Criteo file, keep row order, rebuild the segments and sum the moments.

Output (work folder, not committed): feature memmap, flag memmap, row hashes, moments.npz.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.csv as pacsv
from common import ROOT, WORK, save

RAW = ROOT / "data" / "raw" / "criteo" / "criteo-research-uplift-v2.1.csv.gz"
FEATURES = [f"f{i}" for i in range(12)]
CAPACITY = 14_100_000
SHARE_T = 0.85
# v = 12 features, visit, conversion, exposure
DIM = 15


def stream_to_disk() -> int:
    WORK.mkdir(parents=True, exist_ok=True)
    x = np.memmap(WORK / "x.dat", dtype="float64", mode="w+", shape=(CAPACITY, 12))
    flags = np.memmap(WORK / "flags.dat", dtype="uint8", mode="w+", shape=(CAPACITY, 4))
    hashes = np.memmap(WORK / "hash.dat", dtype="uint64", mode="w+", shape=(CAPACITY,))
    reader = pacsv.open_csv(
        pa.input_stream(str(RAW), compression="gzip"),
        read_options=pacsv.ReadOptions(block_size=16 * 1024 * 1024, use_threads=False),
        convert_options=pacsv.ConvertOptions(column_types={f: pa.float64() for f in FEATURES}),
    )
    done = 0
    for batch in reader:
        frame = batch.to_pandas()
        n = len(frame)
        x[done : done + n] = frame[FEATURES].to_numpy("float64")
        for j, name in enumerate(("treatment", "exposure", "visit", "conversion")):
            flags[done : done + n, j] = frame[name].to_numpy("uint8")
        hashes[done : done + n] = pd.util.hash_pandas_object(frame, index=False).to_numpy()
        done += n
    x.flush()
    flags.flush()
    hashes.flush()
    return done


def blocks_of(treatment: np.ndarray) -> list[tuple[int, int, int]]:
    cuts = np.flatnonzero(np.diff(treatment.astype(np.int8))) + 1
    edges = np.concatenate(([0], cuts, [len(treatment)]))
    return [
        (int(a), int(b), int(treatment[a])) for a, b in zip(edges[:-1], edges[1:], strict=False)
    ]


def segments_from_blocks(blocks) -> list[tuple[int, int]]:
    """Walk the file: each segment is one run of one arm plus one run of the other, 85/15.

    The first run of a segment is what is left of the current block. If the next block
    gives 85/15 within one person of the segment total, the whole block is the
    partner; otherwise the
    partner is cut from the next block, rounded to the nearest person.
    """
    segments, start, i = [], 0, 0
    while i < len(blocks) - 1:
        _, end_first, arm_first = blocks[i]
        first = end_first - start
        second = blocks[i + 1][1] - end_first
        share_first = SHARE_T if arm_first == 1 else 1 - SHARE_T
        ratio = (1 - share_first) / share_first
        whole = abs(first - share_first * (first + second)) < 1
        if not whole and round(first * ratio) > second:
            raise RuntimeError(f"block {i}: partner too small")
        end = blocks[i + 1][1] if whole else end_first + int(round(first * ratio))
        segments.append((start, end))
        start = end
        i += 2 if whole else 1
    return segments


def moments(n_rows: int, segments, offset: np.ndarray):
    """count, sum(v), sum(v v') for segment x group (0 C, 1 unexposed, 2 exposed) x visit."""
    x = np.memmap(WORK / "x.dat", dtype="float64", mode="r", shape=(CAPACITY, 12))
    flags = np.memmap(WORK / "flags.dat", dtype="uint8", mode="r", shape=(CAPACITY, 4))
    count = np.zeros((8, 3, 2))
    total = np.zeros((8, 3, 2, DIM))
    cross = np.zeros((8, 3, 2, DIM, DIM))
    for s, (a, b) in enumerate(segments):
        for lo in range(a, b, 500_000):
            hi = min(lo + 500_000, b)
            f = np.array(flags[lo:hi])
            v = np.empty((hi - lo, DIM))
            v[:, :12] = x[lo:hi] - offset
            v[:, 12] = f[:, 2]
            v[:, 13] = f[:, 3]
            v[:, 14] = f[:, 1]
            group = np.where(f[:, 0] == 0, 0, np.where(f[:, 1] == 1, 2, 1))
            key = group * 2 + f[:, 2]
            for g in range(3):
                for y in range(2):
                    part = v[key == g * 2 + y]
                    count[s, g, y] += len(part)
                    total[s, g, y] += part.sum(axis=0)
                    cross[s, g, y] += part.T @ part
    assert int(count.sum()) == n_rows
    return count, total, cross


def main() -> None:
    n = stream_to_disk()
    flags = np.memmap(WORK / "flags.dat", dtype="uint8", mode="r", shape=(CAPACITY, 4))[:n]
    x = np.memmap(WORK / "x.dat", dtype="float64", mode="r", shape=(CAPACITY, 12))
    treatment, exposure = np.array(flags[:, 0]), np.array(flags[:, 1])
    visit, conversion = np.array(flags[:, 2]), np.array(flags[:, 3])
    blocks = blocks_of(treatment)
    segments = segments_from_blocks(blocks)
    cuts_inside = [b for _, b in segments[:-1] if b not in {blk[1] for blk in blocks}]
    offset = x[:200_000].mean(axis=0)
    count, total, cross = moments(n, segments, offset)
    np.savez(
        WORK / "moments.npz",
        count=count,
        total=total,
        cross=cross,
        offset=offset,
        segments=np.array(segments),
        n=n,
    )
    jumps = {
        str(cut): [float(x[cut - 5000 : cut, 0].mean()), float(x[cut : cut + 5000, 0].mean())]
        for cut in cuts_inside
    }
    hashes = np.array(np.memmap(WORK / "hash.dat", dtype="uint64", mode="r", shape=(CAPACITY,))[:n])
    hashes.sort()
    distinct = int(1 + np.count_nonzero(np.diff(hashes)))
    save(
        "criteo_base",
        {
            "rows": n,
            "treatment": int(treatment.sum()),
            "control": int(n - treatment.sum()),
            "visit": int(visit.sum()),
            "conversion": int(conversion.sum()),
            "exposure": int(exposure.sum()),
            "exposed_in_control": int(((treatment == 0) & (exposure == 1)).sum()),
            "conversion_without_visit": int(((conversion == 1) & (visit == 0)).sum()),
            "blocks": len(blocks),
            "leading_treatment_rows": blocks[0][1] if blocks[0][2] == 1 else 0,
            "segments": segments,
            "segment_last_rows": [b for _, b in segments],
            "cuts_inside_blocks": cuts_inside,
            "segment_share_gap_people": [
                float(treatment[a:b].sum() - SHARE_T * (b - a)) for a, b in segments
            ],
            "f0_mean_before_after_cut": jumps,
            "distinct_rows": distinct,
        },
    )
    print("rows", n, "blocks", len(blocks), "segments", [b for _, b in segments])
    print("cuts inside blocks", cuts_inside, "distinct", distinct)


if __name__ == "__main__":
    main()
