import csv
from pathlib import Path

import matplotlib.pyplot as plt

RESULTS_DIR = Path(__file__).resolve().parent

USER_COUNTS = [1, 10, 50]

MODES = ["precomputed", "ondemand"]

ENDPOINTS = ["Student Profile", "Course Report"]


def read_results(mode, users, endpoint):
    suffix = "1user" if users == 1 else f"{users}users"
    filename = RESULTS_DIR / f"{mode}_{suffix}_stats.csv"

    with filename.open() as file:
        reader = csv.DictReader(file)

        for row in reader:
            if row["Name"] == endpoint:
                return float(row["Average Response Time"])

    raise ValueError(f"Endpoint not found: {endpoint}")


fig, axes = plt.subplots(1, 2, figsize=(13, 5))

for ax, endpoint in zip(axes, ENDPOINTS):
    for mode in MODES:
        values = [
            read_results(mode, users, endpoint)
            for users in USER_COUNTS
        ]

        label = (
            "Precomputed" if mode == "precomputed"
            else "On-demand"
        )

        ax.plot(
            USER_COUNTS,
            values,
            marker="o",
            linewidth=2,
            label=label,
        )

        for users, value in zip(USER_COUNTS, values):
            ax.annotate(
                f"{value:.1f}",
                (users, value),
                textcoords="offset points",
                xytext=(0, 8),
                ha="center",
                fontsize=9,
            )

    ax.set_title(endpoint)
    ax.set_xlabel("Concurrent users")
    ax.set_ylabel("Average response time (ms)")
    ax.set_xticks(USER_COUNTS)
    ax.set_yscale("log")
    ax.grid(True, alpha=0.3)
    ax.legend()

fig.suptitle(
    "Aculator Performance: Precomputed vs On-demand",
    fontsize=15,
    fontweight="bold",
)

fig.tight_layout()

output = RESULTS_DIR / "performance_comparison.png"

fig.savefig(output, dpi=300, bbox_inches="tight")

plt.close(fig)

print(f"Graph saved to: {output}")