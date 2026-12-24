"""Frozen validation plan: seeds, run counts and thresholds, fixed before the first full run."""

SEED = 58_140_977  # every stream is default_rng([SEED, stream, chunk])

# Thresholds (design section 9, not to be relaxed)
REL_TOL = 1e-8
COVERAGE_BAND = (0.945, 0.955)
TYPE_ONE_BAND = (0.0485, 0.0515)
BOUNDARY_TOL = 0.002
DIAGNOSIS_MIN_CORRECT = 0.95
SMD_LIMIT = 0.01

# Extra checks outside section 9
FALSE_ALARM_BAND = (0.045, 0.055)  # decision rules under no effect, 20,000 runs
POWER_BAND = (0.795, 0.805)  # achieved power in simulation when 0.80 is planned
LAMBDA_AGREEMENT = 0.01  # own estimator against the library on the real segments

COVERAGE_RUNS = 20_000
TYPE_ONE_RUNS = 200_000
BEHAVIOUR_RUNS = 20_000
DIAGNOSIS_RUNS = 200  # per scenario and exposure rate
DIAGNOSIS_CHUNK = 20

# Published two-sided O'Brien-Fleming type bounds, CRAN vignette of R package ldbounds 2.x
PUBLISHED_FRACTIONS = (0.2, 0.4, 0.6, 0.8, 1.0)
PUBLISHED_BOUNDS = (4.8769, 3.3569, 2.6803, 2.2898, 2.0310)
# Same vignette, Haybittle-Peto example: bounds and per-look exit probabilities
PETO_BOUNDS = (3.0, 3.0, 1.9751)
PETO_EXIT = (0.0026998, 0.0022234, 0.0450766)

SCHEDULES = {
    "K5": tuple((i + 1) / 5 for i in range(5)),
    "K7": tuple((i + 1) / 7 for i in range(7)),
    "K14": tuple((i + 1) / 14 for i in range(14)),
    "K28": tuple((i + 1) / 28 for i in range(28)),
    "irregular": (0.05, 0.1, 0.3, 0.35, 0.7, 0.95, 1.0),
}

PROPORTION_CONFIGS = {
    "balanced": dict(pc=0.05, pt=0.055, nc=20_000, nt=20_000),
    "rare_85_15": dict(pc=0.022, pt=0.0245, nc=15_000, nt=85_000),
}
# never-takers convert at p_never, compliers at p_complier without and +effect with exposure
IV_CONFIGS = {
    "rare_85_15": dict(
        n=200_000, share_t=0.85, exposed=0.04, p_never=0.02, p_complier=0.25, effect=0.10
    ),
    "balanced": dict(
        n=20_000, share_t=0.5, exposed=0.3, p_never=0.05, p_complier=0.20, effect=0.05
    ),
}
ADJUST_CONFIGS = {
    "continuous_50_50": dict(kind="continuous", n=4_000, share_t=0.5),
    "continuous_80_20": dict(kind="continuous", n=5_000, share_t=0.8),
    "binary_50_50": dict(kind="binary", n=20_000, share_t=0.5),
}
RATIO_CONFIGS = {
    "balanced": dict(nc=4_000, nt=4_000, lift=0.10),
    "unbalanced": dict(nc=2_000, nt=8_000, lift=0.10),
}
RCI_CONFIGS = {
    "K5": dict(looks=5, per_look=4_000, pc=0.10, pt=0.11),
    "K14": dict(looks=14, per_look=1_500, pc=0.10, pt=0.11),
}
DECIDE_CONFIGS = {
    "one_look_50_50": dict(looks=1, total=42_000, share=0.5, rate=0.05),
    "one_look_85_15": dict(looks=1, total=42_000, share=0.85, rate=0.05),
    "looks14_50_50": dict(looks=14, total=42_000, share=0.5, rate=0.05),
    "looks14_85_15": dict(looks=14, total=42_000, share=0.85, rate=0.05),
}
DIAGNOSIS_SIZE = 1_400_000  # default 85/15 split leaves about 210,000 in control
DIAGNOSIS_SMALL_SIZE = 20_000
DIAGNOSIS_RATES = (None, 0.02)  # None = the generator default
OWN_DIAGNOSIS = dict(
    n_control=200_000, n_treatment=1_000_000, exposed=0.02, rare_exposed=0.0005, keep_negative=0.10
)
SESSION_USERS = 10_000
SESSION_CONFIGS = {
    "default": {},
    "mild": dict(
        mean_sessions=2.0, concentration=20.0, rate_one_session=0.06, rate_many_sessions=0.08
    ),
}
