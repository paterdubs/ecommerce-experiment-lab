"""Sufficient statistics of one group of people: count, sums and raw cross-products.

For people i = 1..n with feature vector x_i this module keeps

    n,    t = sum_i x_i,    Q = sum_i x_i x_i'

Three numbers per group are enough for every later mean and covariance:

    mean = t / n
    S    = (Q - t t' / n) / (n - 1)          sample covariance

and two disjoint groups are merged by adding n, t and Q (exposed + unexposed = treatment).
No person-level data is needed after the table has been built.

Numerical precision
-------------------
Q - t t'/n subtracts two large, nearly equal numbers when the mean is far from zero
compared with the standard deviation. In float64 (about 16 significant digits) the relative
error of a variance is roughly 1e-16 * (1 + mean^2 / variance), times a small factor for
the rounding accumulated while summing. A mean of 25 with a standard deviation of 0.1 still
leaves about 10 correct digits. Sums must be accumulated in float64: float32 input is
converted before anything is added up.

A variance that is not above `CONSTANT_TOLERANCE` times Q_jj / n cannot be told apart from
rounding noise, so the column is reported as constant (variance and covariances exactly 0).
With a mean of 25 this happens below a standard deviation of about 8e-5.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

CONSTANT_TOLERANCE = 1e-11

# Rows converted to float64 at a time, to keep temporary memory small.
_CHUNK = 250_000


@dataclass(frozen=True, eq=False)
class Moments:
    """Count, sums and raw cross-products of the named columns for one group."""

    columns: tuple[str, ...]
    n: int
    total: np.ndarray  # shape (k,)
    cross: np.ndarray  # shape (k, k), sum of x_i * x_j (not centred)

    def __post_init__(self) -> None:
        columns = tuple(self.columns)
        total = np.array(self.total, dtype=np.float64)  # private copies
        cross = np.array(self.cross, dtype=np.float64)
        k = len(columns)
        if k == 0 or len(set(columns)) != k:
            raise ValueError("columns must be a non-empty list of distinct names")
        if int(self.n) != self.n or self.n < 0:
            raise ValueError(f"n must be a non-negative integer, got {self.n!r}")
        if total.shape != (k,) or cross.shape != (k, k):
            raise ValueError(f"expected total of shape ({k},) and cross of shape ({k}, {k})")
        if not (np.isfinite(total).all() and np.isfinite(cross).all()):
            raise ValueError("total and cross must be finite")
        total.flags.writeable = False
        cross.flags.writeable = False
        object.__setattr__(self, "columns", columns)
        object.__setattr__(self, "n", int(self.n))
        object.__setattr__(self, "total", total)
        object.__setattr__(self, "cross", cross)

    @classmethod
    def from_array(cls, data: np.ndarray, columns: Sequence[str]) -> Moments:
        """Summarise a (people x columns) array. Zero rows give an empty group."""
        data = np.asarray(data)
        columns = tuple(columns)
        if data.ndim != 2 or data.shape[1] != len(columns):
            raise ValueError(f"data must have shape (n, {len(columns)}), got {data.shape}")
        total = np.zeros(len(columns))
        cross = np.zeros((len(columns), len(columns)))
        for start in range(0, data.shape[0], _CHUNK):
            block = np.ascontiguousarray(data[start : start + _CHUNK], dtype=np.float64)
            total += block.sum(axis=0)
            cross += block.T @ block
        return cls(columns, data.shape[0], total, cross)

    def __add__(self, other: Moments) -> Moments:
        """Moments of the union of two groups that share no person."""
        if not isinstance(other, Moments):
            return NotImplemented
        if other.columns != self.columns:
            raise ValueError("both groups must have the same columns in the same order")
        return Moments(
            self.columns, self.n + other.n, self.total + other.total, self.cross + other.cross
        )

    def mean(self) -> np.ndarray:
        if self.n == 0:
            raise ValueError("an empty group has no mean")
        return self.total / self.n

    def cov(self) -> np.ndarray:
        """Sample covariance (divisor n - 1); constant columns are exactly zero."""
        if self.n < 2:
            raise ValueError("a covariance needs at least two people")
        centred = self.cross - np.outer(self.total, self.total) / self.n
        constant = np.diag(centred) <= CONSTANT_TOLERANCE * np.diag(self.cross)
        centred[constant, :] = 0.0
        centred[:, constant] = 0.0
        return centred / (self.n - 1)

    def select(self, names: Sequence[str]) -> Moments:
        """The same group restricted to some columns, in the order given."""
        missing = [name for name in names if name not in self.columns]
        if missing:
            raise ValueError(f"unknown columns: {missing}")
        index = [self.columns.index(name) for name in names]
        return Moments(tuple(names), self.n, self.total[index], self.cross[np.ix_(index, index)])
