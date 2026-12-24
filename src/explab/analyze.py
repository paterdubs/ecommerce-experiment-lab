"""Run the analysis scripts in `analysis/`, which write `reports/results/`.

The scripts are part of the repository, not of the package, so this command needs
a source checkout. They run one at a time, each in a fresh interpreter, which
also releases the memory of one before the next starts.
"""

import os
import subprocess
import sys
from pathlib import Path

from explab import config

# In running order: part B reads the lambda estimates written by part A. Part D reads only
# the GA4 aggregates committed in `data/published/ga4/`, so it needs no download.
STEPS = ("a_trustworthiness.py", "b_effects.py", "c_peeking.py", "d_funnel.py")
MAX_THREADS = "3"

EXIT_FAILED = 1
EXIT_INTERRUPTED = 130


def _environment() -> dict[str, str]:
    env = dict(os.environ)
    # The scripts print Vietnamese, which the default Windows code page cannot encode.
    env["PYTHONIOENCODING"] = "utf-8"
    for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS"):
        env.setdefault(name, MAX_THREADS)
    return env


def run(*, root: Path | None = None) -> int:
    """Run every step from the project root and stop at the first failure."""
    root = root or config.ROOT
    scripts = [root / "analysis" / name for name in STEPS]
    missing = [script.name for script in scripts if not script.is_file()]
    if missing:
        print(
            f"Không tìm thấy {', '.join(missing)} trong {root / 'analysis'}. "
            "Lệnh `analyze` cần bản mã nguồn đầy đủ (clone kho mã rồi `uv sync`), "
            "không chạy được từ gói đã cài.",
            file=sys.stderr,
        )
        return EXIT_FAILED
    env = _environment()
    for script in scripts:
        print(f"Đang chạy analysis/{script.name} ...", flush=True)
        try:
            code = subprocess.run(
                [sys.executable, str(script)], cwd=root, env=env, check=False
            ).returncode
        except KeyboardInterrupt:
            print(f"Đã dừng khi đang chạy analysis/{script.name}.", file=sys.stderr)
            return EXIT_INTERRUPTED
        except OSError as error:
            print(f"Không chạy được analysis/{script.name}: {error}", file=sys.stderr)
            return EXIT_FAILED
        if code != 0:
            print(f"Phân tích analysis/{script.name} lỗi (mã {code}).", file=sys.stderr)
            return code if code > 0 else EXIT_FAILED
    return 0
