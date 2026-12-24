"""One pass over the person-level Criteo table: feature moments for every analysis in part A.

Two things are collected, both as `Moments` of the 12 features:

- cells: segment x treatment x exposure x visit (the `visit` split is needed to re-weight
  people by label);
- placebo splits: the treatment group of every segment is cut at random into parts of about
  85% and 15%, `SPLITS` times. Nothing but chance separates the two parts.
"""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from explab import build
from explab.stats.moments import Moments

SEGMENTS = tuple("ABCDEFGH")
SPLITS = 200
SMALL_PART_SHARE = 0.15
SEED = 20261224
BATCH_ROWS = 50_000

_WIDTH = len(build.FEATURES)
_UPPER = np.triu_indices(_WIDTH)

# (segment, treatment, exposure, visit)
CellKey = tuple[str, int, int, int]


@dataclass(frozen=True)
class Scan:
    cells: dict[CellKey, Moments]
    # segment -> the small (about 15%) part of each placebo split
    placebo: dict[str, list[Moments]]


class _PlaceboSums:
    """Running count, sums and cross-products of the small part of every split."""

    def __init__(self) -> None:
        self.n = np.zeros(SPLITS)
        self.total = np.zeros((SPLITS, _WIDTH))
        self.cross = np.zeros((SPLITS, len(_UPPER[0])))

    def add(self, features: np.ndarray, rng: np.random.Generator) -> None:
        member = rng.random((len(features), SPLITS), dtype=np.float32) < SMALL_PART_SHARE
        member = member.astype(np.float64).T
        self.n += member.sum(axis=1)
        self.total += member @ features
        self.cross += member @ (features[:, _UPPER[0]] * features[:, _UPPER[1]])

    def moments(self) -> list[Moments]:
        result = []
        for split in range(SPLITS):
            cross = np.zeros((_WIDTH, _WIDTH))
            cross[_UPPER] = self.cross[split]
            cross = cross + np.triu(cross, 1).T
            result.append(Moments(build.FEATURES, int(self.n[split]), self.total[split], cross))
        return result


def _add_cells(
    cells: dict[CellKey, Moments], label: str, flags: np.ndarray, features: np.ndarray
) -> None:
    code = flags[:, 0] * 4 + flags[:, 1] * 2 + flags[:, 2]
    for value in np.unique(code):
        value = int(value)
        key = (label, value // 4, value // 2 % 2, value % 2)
        part = Moments.from_array(features[code == value], build.FEATURES)
        cells[key] = cells[key] + part if key in cells else part


def scan(path: Path) -> Scan:
    """Read the table once, in file order, so that the seeded splits are reproducible."""
    rng = np.random.default_rng(SEED)
    cells: dict[CellKey, Moments] = {}
    sums = {label: _PlaceboSums() for label in SEGMENTS}
    columns = ["segment", "treatment", "exposure", "visit", *build.FEATURES]
    labels = pa.array(SEGMENTS)
    with pq.ParquetFile(path) as source:
        for batch in source.iter_batches(batch_size=BATCH_ROWS, columns=columns):
            segment = pc.index_in(batch["segment"], value_set=labels).to_numpy(zero_copy_only=False)
            flags = np.column_stack(
                [
                    batch[name].to_numpy(zero_copy_only=False).astype(np.int64)
                    for name in ("treatment", "exposure", "visit")
                ]
            )
            features = np.column_stack(
                [batch[name].to_numpy(zero_copy_only=False) for name in build.FEATURES]
            )
            for index in np.unique(segment):
                label = SEGMENTS[int(index)]
                mask = segment == index
                _add_cells(cells, label, flags[mask], features[mask])
                treated = mask & (flags[:, 0] == 1)
                if treated.any():
                    sums[label].add(features[treated], rng)
    return Scan(cells, {label: part.moments() for label, part in sums.items()})
