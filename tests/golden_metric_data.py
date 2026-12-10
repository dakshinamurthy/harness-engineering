"""The metric-layer golden values, read from .sdlc/metric-layer/golden-data.json (review CR-1).

Tests take GD-001..GD-006 from here, so the file the user accepted stays the one source of the figures.
"""

import json
from pathlib import Path

GOLDEN_FILE = Path(__file__).resolve().parents[1] / ".sdlc" / "metric-layer" / "golden-data.json"
CASES = {case["id"]: case for case in json.loads(GOLDEN_FILE.read_text(encoding="utf-8"))}
GOLDEN = {case_id: case["expected"] for case_id, case in CASES.items()}
# golden-data.md names each case's question; evals/golden.toml names them by id.
QUESTION_BY_CASE = {"GD-001": "emea-march", "GD-002": "emea-change", "GD-003": "emea-driver",
                    "GD-004": "completed-orders-jan", "GD-005": "online-share-april", "GD-006": "march-as-of-april"}
