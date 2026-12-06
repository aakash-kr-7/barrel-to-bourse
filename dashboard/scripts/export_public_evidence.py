"""Export reviewed aggregate exhibits for the public site from the fixed study bundle."""

from __future__ import annotations

import json
from collections import defaultdict
from statistics import median

from crn import paths


def load(name: str) -> dict:
    return json.loads((paths.DASHBOARD_DATA_DIR / "results" / f"{name}.json").read_text("utf-8"))


def rounded(number: float | None, digits: int = 3) -> float | None:
    return round(number, digits) if number is not None else None


def estimate(row: dict) -> list:
    return [*(rounded(row[key]) for key in ("value", "ci_lo", "ci_hi")), row["n"]]


def main() -> None:
    meta = json.loads((paths.DASHBOARD_DATA_DIR / "meta.json").read_text("utf-8"))
    if not (meta["data_source"] == "real" and meta["frozen"]):
        raise ValueError("Public evidence requires the frozen study snapshot")

    q1 = load("q1_corr")
    rolling = load("q2_rolling")
    annual_medians = {}
    for row in rolling["series"]:
        values = defaultdict(list)
        for day, value in zip(rolling["dates"], row["rho"], strict=True):
            if value is not None:
                values[day[:4]].append(value)
        annual_medians[f"{row['pair']}:{row['window']}"] = {
            year: rounded(median(observations), 2)
            for year, observations in values.items()
            if len(observations) >= 30
        }

    public = {
        "correlations": {
            frequency: {
                "n": table["n_periods"],
                "pairs": {
                    f"{cell['x']}__{cell['y']}": [
                        *(rounded(cell[key]) for key in ("r", "ci_lo", "ci_hi")),
                        cell["n"],
                    ]
                    for cell in table["cells"]
                },
            }
            for frequency, table in q1["frequencies"].items()
        },
        "rolling": annual_medians,
        "current": {
            row["pair"]: [estimate(row["latest"]), rounded(row["hist_mean"]["value"])]
            for row in load("q2_kpi")["pairs"]
        },
        "lags": {
            f"{row['x']}__{row['y']}:{row['freq']}": {
                "band": rounded(row["maxstat_band"]),
                "values": [
                    [lag, rounded(rho), n]
                    for lag, rho, n in zip(row["k"], row["rho"], row["n"], strict=True)
                ],
            }
            for row in load("q3_leadlag")["curves"]
            if row["y_return"] == "close_to_close"
        },
        "regimes": {
            split["label"]: [
                [state["label"], row["pair"], estimate(row["rho"])]
                for state in split["states"]
                for row in split["rows"]
                if row["state"] == state["code"] and row["n"] >= 30
            ]
            for split in load("regimes")["splits"]
        },
        "betas": [
            [
                row["factor"],
                row["y"],
                *(rounded(row[key]) for key in ("beta", "ci_lo", "ci_hi")),
                row["n"],
            ]
            for row in load("q4_spread")["betas"]
            if row["freq"] == "daily"
        ],
        "fit": [
            [row["freq"], row["y"], row["spec"], rounded(row["r2"]["value"]), row["n"]]
            for row in load("q5_models")["models"]
        ],
    }
    path = paths.ROOT / "public-companion" / "analysis-data.js"
    encoded = json.dumps(public, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    path.write_text(
        f"// Rounded research summaries. No market observations.\nexport default {encoded};\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"{path.name}: {path.stat().st_size} bytes")


if __name__ == "__main__":
    main()
