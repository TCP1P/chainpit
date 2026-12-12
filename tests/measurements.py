"""Validate a benchmark report before CI stores it as release evidence."""

import json
import math
import sys
from pathlib import Path


def validate(report):
    assert report["image_bytes"] > 0 and report["binary_bytes"] > 0
    assert [s["instances"] for s in report["samples"]] == [0, 1, 5]
    for row in report["samples"]:
        count = row["instances"]
        assert "skipped" not in row, f"Missing {count}-instance measurement"
        assert row["cpu_sample_ms"] >= 1900
        assert len(row["startup_ms"]) == count and all(t > 0 for t in row["startup_ms"])
        assert row["cleanup_ms"] >= 0
        processes = row["processes"]
        assert [p["role"] for p in processes] == ["launcher"] + ["simulator"] * count
        assert sum(p["rss"] for p in processes) == row["rss_bytes"] > 0
        assert sum(p["disk_bytes"] for p in processes) == row["disk_bytes"]
        assert all(p["cpu"] >= 0 and p["written"] >= 0 for p in processes)
        assert math.isclose(
            sum(p["cpu"] for p in processes), row["cpu_percent"], rel_tol=1e-5
        )


if __name__ == "__main__":
    for file in sys.argv[1:]:
        data = json.loads(Path(file).read_text())
        if "runs" in data:
            chains = {
                d.name
                for d in Path("templates").iterdir()
                if d.is_dir() and d.name != "common"
            }
            assert {run["chain"] for run in data["runs"]} == chains
            assert len(data["runs"]) == len(chains)
        for report in data.get("runs", [data]):
            validate(report)
            print(report["chain"], "0/1/5 measurements verified")
