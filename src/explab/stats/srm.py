"""Sample ratio mismatch (SRM): do the group sizes match the planned split?

Chi-square goodness of fit for k >= 2 groups, with O_i people observed in group i and
E_i = share_i * N expected:

    X2 = sum_i (O_i - E_i)^2 / E_i,     p-value = P(chi2 with k - 1 df > X2)

A mismatch is flagged when p-value < 0.001. The threshold is far below 0.05 because the
check is repeated on every experiment and often every day, and a flag means "throw the
result away and find the bug" (Fabijan et al., 2019, KDD, "Diagnosing Sample Ratio
Mismatch in Online Controlled Experiments").

Assumptions: people are assigned independently, each with the planned probabilities.
The planned shares are an input. They are never guessed: a 70/30 design tested against
50/50 would look broken.

Small samples: the chi-square approximation is not trusted when some E_i is below
`MIN_EXPECTED_COUNT`. With two groups the exact binomial test (two-sided) replaces it.
With three or more the chi-square p-value is returned with reliable = False.

A passing check does not show that the experiment is sound. It looks only at the group
sizes; the groups can have the right sizes and still contain different kinds of people
(for example when the sample was rebuilt to the planned ratio). Compare the features of
the groups as well.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from scipy.stats import binomtest, chi2

from explab.stats.proportions import check_count, check_open_unit

SRM_THRESHOLD = 0.001
# Cochran's rule of thumb for the chi-square approximation.
MIN_EXPECTED_COUNT = 5
# Shares such as 1/3 do not add up to 1 exactly in floating point.
_SHARE_SUM_TOLERANCE = 1e-9


@dataclass(frozen=True)
class SrmResult:
    observed: tuple[int, ...]
    expected_counts: tuple[float, ...]
    observed_shares: tuple[float, ...]
    expected_shares: tuple[float, ...]
    statistic: float  # chi-square statistic, also reported next to the exact p-value
    dof: int
    p_value: float
    threshold: float
    mismatch: bool  # p_value < threshold
    method: str  # "chi_square" or "binomial_exact"
    reliable: bool


def srm_test(
    observed: Sequence[int],
    expected_shares: Sequence[float],
    *,
    threshold: float = SRM_THRESHOLD,
) -> SrmResult:
    """Test the group sizes against the planned shares, which must add up to 1."""
    counts = tuple(check_count("observed", value) for value in observed)
    if len(counts) < 2:
        raise ValueError(f"observed must list at least two groups, got {len(counts)}")
    if len(expected_shares) != len(counts):
        raise ValueError(
            f"expected_shares must have one entry per group: got {len(expected_shares)} "
            f"shares for {len(counts)} groups"
        )
    shares = tuple(check_open_unit("expected_shares", value) for value in expected_shares)
    share_sum = math.fsum(shares)
    if abs(share_sum - 1) > _SHARE_SUM_TOLERANCE:
        raise ValueError(f"expected_shares must add up to 1, got {share_sum!r}")
    total = sum(counts)
    if total == 0:
        raise ValueError(f"observed must contain at least one person, got {counts}")
    threshold = check_open_unit("threshold", threshold)

    expected = tuple(share / share_sum * total for share in shares)
    statistic = math.fsum((o - e) ** 2 / e for o, e in zip(counts, expected, strict=True))
    dof = len(counts) - 1

    large_enough = min(expected) >= MIN_EXPECTED_COUNT
    if not large_enough and len(counts) == 2:
        method, reliable = "binomial_exact", True
        p_value = float(binomtest(counts[0], total, shares[0] / share_sum).pvalue)
    else:
        method, reliable = "chi_square", large_enough
        p_value = float(chi2.sf(statistic, dof))

    return SrmResult(
        observed=counts,
        expected_counts=expected,
        observed_shares=tuple(count / total for count in counts),
        expected_shares=shares,
        statistic=statistic,
        dof=dof,
        p_value=p_value,
        threshold=threshold,
        mismatch=p_value < threshold,
        method=method,
        reliable=reliable,
    )
