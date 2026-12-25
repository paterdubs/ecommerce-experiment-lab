# A/B Experiment Lab

[Tiếng Việt](README.md)

A tool that helps a product analyst decide **whether an A/B test can be trusted, whether the new version should ship, and how many users are needed**. The project also analyses a purchase funnel to pick a step worth testing. The web app and the linked reports are in Vietnamese.

**Try it:** https://ecommerce-experiment-lab.streamlit.app (no sign-in; if the app is asleep, press the wake-up button and wait a moment)

![Verdict page, pre-filled with an example that uses assumed numbers](docs/images/ket-luan.png)

## Three findings

**1. A correct split ratio does not mean the two groups are alike.** This project splits Criteo's advertising dataset into 8 segments (our own inference, not something the publisher states). All 8 match the 85/15 ratio (p of 0.995 or higher), which is close to guaranteed because the data was resampled to that ratio. Yet in the 4 segments B, C, D and H the largest feature gap between the groups (SMD, in standard deviations) is 0.055 to 0.130, while none of 200 random placebo splits in those segments exceeded 0.012. The cause has not been established. [Details](reports/trustworthiness.md)

**2. Comparing people who saw the ad with people who did not overstates the effect.** In segment A, by roughly 3.5 times or more for visits and 2.2 times for conversions in every scenario tried. Segment A **fails the λ criterion** (λ measures whether the control group holds its share of "would have seen the ad" people; 1 means it does, we measured 0.962). Each figure therefore comes with a sensitivity range: how far the result moves if that imbalance is real. It is not a confidence interval. [Details](reports/results/notes_effects.md)

| Segment A (fails the λ criterion), visits, percentage points | Estimate [95% confidence interval] | Sensitivity |
|---|---|---|
| Naive: saw the ad minus did not | 35.44 [35.20; 35.69] | |
| CACE: effect on those who actually saw it | 10.11 [8.90; 11.32] | 6.28 to 10.11 |
| ITT: effect over everyone assigned | 0.266 [0.234; 0.298] | 0.136 to 0.266 |

**3. Peeking inflates false alarms.** We split 983,259 real users at random into two groups with no difference between them, then looked 14 times using the 1.96 threshold: "a difference" appeared 22.3% (visits) and 21.8% (conversions) of the time instead of 5%. The O'Brien-Fleming sequential boundary (strict early, relaxing later) kept it at 5.1% and 4.8%. The "days" are artificial because Criteo has no time column. [Details](reports/results/notes_peeking.md)

## Validation of the statistics library

Thresholds were fixed before the first full run. 104 of 110 checks with a threshold pass; the two items that fail are reported as they are.

| Threshold set in advance | Measured | Result |
|---|---|---|
| Agreement with statsmodels/scipy, relative error below 1e-8 | at most 6.5e-12 (after converting between formula conventions) | pass |
| 95% intervals cover 94.5 to 95.5% (22 setups, 20,000 runs each) | 94.86% to 95.28% | pass |
| Type I error of sequential boundaries 4.85 to 5.15% (200,000 runs) | 4.90% to 5.02% | pass |
| Boundaries within 0.002 of published values | 1.1e-04 | pass |
| λ diagnosis correct in at least 95% of simulated runs | 67% to 100% | **fail** (2 of 12 cases) |
| Segment used for causal claims: SMD below 0.01 and λ interval containing 1 | SMD 0.0032; λ 0.962, 99% interval [0.925; 0.998] | **fail** (segment A, 4 check rows) |

Full table: [reports/validation.md](reports/validation.md). Formulas and reasoning: [docs/METHODS.md](docs/METHODS.md). Recommendations for decision makers: [reports/recommendations.md](reports/recommendations.md).

CI on GitHub runs 1,187 fast tests; 44 long simulation tests run separately every week; 24 tests that need a BigQuery account are not part of CI. Code coverage is 98.67%, and 99.53% for the statistics and decision code (measured on a clean clone; CI requires at least 85% and 95%).

## The purchase funnel and one experiment worth running

A funnel shows how many **sessions** (visits) go on from one step to the next. These numbers are **descriptive**, not causal. They come from Google's obfuscated GA4 sample, 26 November 2020 to 31 January 2021. Before that period, add-to-cart was barely recorded, so it is left out.

- **Chosen step: view a product → add to cart.** Of 54,315 product-view sessions, 26.3% [25.9; 26.7] added to cart (44,217 people). This step loses 40,025 sessions; the next two lose 9,201 and 2,382.
- Landing → product view loses more (213,043 sessions) but was not chosen, on the assumption that many visits carry no intent to buy. The selection criterion was written down after the totals per step had been seen.
- **Intervals must be computed per person**, because one person has several sessions. Splitting real users into two identical groups, 20,000 times per metric: the per-person method raised false alarms 5.1 to 5.2% of the time (target 5%), treating every session as a separate person up to 9.2%.
- **Proposed experiment, not run:** enrol for 4 weeks (7 weeks including a dry run and the purchase follow-up) for at least an 80% chance of detecting a 10% relative rise (about 2 percentage points) in the share of sessions that add to cart. Basis: **per session, January baseline** (19.6%). A 5% rise would take 14 weeks on the same basis. Computed **per person** (people who viewed a product and added to cart), on the **baseline of all 67 days** (26.7%) with a single look, the 10% rise takes about 2 weeks; the plan uses January to be on the safe side.

All 15 GA4 control totals, each computed by two independently written queries, agree. Details (in Vietnamese): [funnel analysis](reports/results/notes_funnel.md), [experiment design](reports/experiment_design.md).

![Purchase funnel page: the step from product view to add to cart is chosen](docs/images/pheu.png)

## What the web app does

| Page | What you can do |
|---|---|
| Verdict ("Kết luận thí nghiệm") | Paste users and conversions for two groups, get one of five conclusions |
| Sample size ("Cần bao nhiêu người") | Enter a baseline rate and the change worth detecting, get users and weeks |
| Peeking ("Nhìn trộm") | Pick a number of looks, watch false alarms grow and the boundary contain them |
| Real experiment ("Thí nghiệm thật") | Compare three estimates on Criteo, see which segments are unusable |
| Purchase funnel ("Phễu mua hàng") | See which step loses the most sessions, filter by device or channel, send the baseline rate to the sample size page |
| Methods and limits ("Phương pháp và giới hạn") | Formulas, validation table, sources |

![Real experiment page: naive comparison against CACE in segment A](docs/images/thi-nghiem-that.png)

![Peeking page: simulated false alarm rate by number of looks](docs/images/nhin-tron.png)

## Running it

You need Git and [uv](https://docs.astral.sh/uv/) (uv takes care of Python 3.12). The app runs on your machine.

```bash
git clone https://github.com/paterdubs/ecommerce-experiment-lab.git
cd ecommerce-experiment-lab
uv sync
uv run streamlit run app/Home.py
```

This works straight after cloning: the aggregate tables ship in `data/published/`, so no raw data or account is needed.

To recompute everything from scratch:

```bash
uv run explab all
```

It downloads the raw data (Criteo about 311 MB, ASOS about 2.7 MB), builds the tables, checks them against control totals, runs the analyses and exports the results. It overwrites `reports/results/` and `data/published/` and takes a few minutes. The funnel part is recomputed from the aggregates already in `data/published/ga4/` and needs no BigQuery.

Only **re-extracting** the GA4 numbers from BigQuery needs a Google Cloud account of your own:

```bash
cp .env.example .env                              # fill in your Project ID
uv run --env-file .env explab ga4 login           # sign in through the browser
uv run --env-file .env explab ga4 dry-run         # estimate the bytes scanned, runs no query
uv run --env-file .env explab ga4 check           # compare with the control totals
uv run --env-file .env explab ga4 extract         # write data/published/ga4/
```

Every query carries a byte cap. The `.env` file is not committed.

Code checks:

```bash
uv run ruff check .
uv run pytest -m "not slow and not cloud"
```

## Architecture

```mermaid
flowchart LR
    RAW[Criteo, ASOS<br/>raw data] --> DB[DuckDB<br/>control totals, aggregates]
    BQ[GA4 sample<br/>on BigQuery] -- byte-capped queries --> AGG[data/published/ga4<br/>aggregates]
    DB --> ANA[Analysis scripts]
    AGG --> ANA
    LIB[explab.stats] --> ANA
    SIM[Simulations with known truth] -. validate .-> LIB
    ANA --> RES[reports/results] --> PUB[data/published]
    PUB --> APP[Streamlit app]
    LIB --> APP
```

```text
src/explab/     library: stats/, simulate/, ga4/, decision.py, the explab commands
analysis/       analysis scripts: a_ trust, b_ effects, c_ peeking, d_ funnel
app/            Streamlit app
sql/ga4/        BigQuery queries for the funnel
data/published/ aggregate tables for the app; ga4/ holds the funnel extract
reports/        reports, the experiment design and results/
tests/          tests, self-made fixtures, validation suite
docs/           METHODS, design
```

## Main trade-offs

| Chosen | Rejected | Cost |
|---|---|---|
| O'Brien-Fleming boundaries for repeated looks | Pocock, mSPRT | The maximum sample size must be set in advance, and it is 4.2% larger than for a single look (14 looks). Pocock needs 25.8% more |
| Own formulas in numpy and scipy | Calling statsmodels directly | They have to be validated; statsmodels is only the reference in tests |
| Computing from per-group sums and cross-products | Loading 14 million rows into memory | No fourth moments, so Lin regression uses classical OLS errors, not sandwich errors |
| Keeping the λ threshold and reporting segment A as failing, with sensitivity | Loosening the threshold so segment A passes | The headline result is weaker and needs a caveat everywhere |
| Extracting GA4 aggregates once; app and analysis read files | Querying BigQuery on every use | The app filters by device or by channel, not both: the device by channel cells have session counts but no per-user distribution, so no confidence interval can be computed for them |

## Limitations

- Only segment A supports a claim that the ad caused a change, and segment A fails the λ criterion. For B, C, D and H there are only differences between groups.
- Criteo resampled the data before publishing. Absolute numbers describe this dataset, not the real effect of Criteo's advertising.
- A "consistent" diagnosis is not proof of balance: for one kind of sampling the diagnosis caught the problem in only 67% of simulated runs.
- The 8 segments are inferred. Criteo has no user ID (duplicate rows are kept) and no timestamps.
- In ASOS, 20 comparisons crossed 1.96 at some point and then lost significance. The truth is unknown, so we do not call them false alarms.
- Coverage and Type I error figures hold only for the simulated setups.
- The funnel shows where users stop, not why. The data is obfuscated, covers 67 days and includes the holiday season. The weekly view → add-to-cart rate goes from 35.4% down to 17.0%.
- GA4 has recording gaps: in the period used, 25.3% of sessions with a purchase fall outside the closed funnel (they did not pass the earlier steps), and 33.1% of sessions have no known channel.
- The designed experiment **has not been run**. More add-to-cart does not guarantee more revenue.
- There is no public web link yet.

## Data sources and licenses

These datasets come from different companies and are not merged into one story. The repository holds no raw data.

| Source | Used for | License |
|---|---|---|
| [Criteo Uplift v2.1](https://huggingface.co/datasets/criteo/criteo-uplift). Diemert, Betlei, Renaudin, Amini, *A Large Scale Benchmark for Uplift Modeling*, AdKDD 2018 | Causal inference, placebo splits | [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): **non-commercial**; derived numbers keep the same license |
| [ASOS Digital Experiments](https://osf.io/64jsb/). Liu, Cardoso, Couturier, McCoy (2021) | Peeking on real timestamps | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| [GA4 sample](https://developers.google.com/analytics/bigquery/web-ecommerce-demo-dataset) | Funnel, experiment design | **Unverified**: the official page states no data license. This repository holds only aggregates, no user identifiers |

The [MIT](LICENSE) license covers the source code. Numbers derived from the datasets, including those in documents and images, follow the license of their source, not MIT. Details by folder: [data/published/](data/published/LICENSE.md), [reports/results/](reports/results/LICENSE.md), [reports/audit/out/](reports/audit/out/LICENSE.md). The source authors do not endorse this project.
