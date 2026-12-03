"""Small CSV writer shared by the output stages.

Outputs are UTF-8 without a BOM, comma-separated, with LF line endings and
no index column. That is the lexical form described in the data contract.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd


def write_csv(frame: pd.DataFrame, path: Path | str) -> None:
    """Write ``frame`` to ``path``, creating parent directories if needed."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(destination, index=False, encoding="utf-8", lineterminator="\n")
