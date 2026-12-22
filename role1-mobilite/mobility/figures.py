"""Graphiques de qualité et d'évaluation du modèle."""
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from .common import LOG, MONTHS, ROOT
from .train import RESULTS

def run():
    figures = RESULTS / "figures"
    figures.mkdir(parents=True, exist_ok=True)
    quality = pd.DataFrame([json.loads((ROOT / "quality" / f"{m}.json").read_text(encoding="utf-8"))
                            for m in MONTHS])
    metrics = json.loads((RESULTS / "metrics.json").read_text(encoding="utf-8"))
    evaluation = pd.read_csv(RESULTS / "evaluation.csv.gz", parse_dates=["hour"])

    fig, ax = plt.subplots(figsize=(8, 4.5))
    colors = ["#4C78A8" if rate <= 5 else "#F58518" for rate in quality.rejection_rate_pct]
    positions = list(range(len(quality)))
    bars = ax.bar(positions, quality.rejection_rate_pct, color=colors)
    ax.axhline(5, color="#E45756", linestyle="--", label="Seuil d'alerte (5 %)")
    ax.set_xticks(positions, list(quality.month))
    ax.set_ylabel("Taux de rejet (%)")
    ax.set_title("Qualité mensuelle — données TLC")
    ax.legend()
    for bar, rate in zip(bars, quality.rejection_rate_pct):
        ax.text(bar.get_x() + bar.get_width() / 2, rate + 0.08, f"{rate:.2f} %", ha="center")
    fig.tight_layout()
    fig.savefig(figures / "quality.png", dpi=120)
    plt.close(fig)

    labels = ["Baseline", "Gradient Boosting", "Modèle final"]
    mae = [metrics["baseline"]["mae"], metrics["gradient_boosting_pure"]["mae"], metrics["selected_model"]["mae"]]
    rmse = [metrics["baseline"]["rmse"], metrics["gradient_boosting_pure"]["rmse"], metrics["selected_model"]["rmse"]]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    x = range(2)
    width = 0.25
    for i, (label, values) in enumerate(zip(labels, zip(mae, rmse))):
        bars = ax.bar([p + (i - 1) * width for p in x], values, width, label=label)
        for bar, value in zip(bars, values):
            ax.text(bar.get_x() + bar.get_width() / 2, value + 0.15, f"{value:.2f}", ha="center")
    ax.set_xticks(list(x), ["MAE", "RMSE"])
    ax.set_ylabel("Erreur (courses / zone / heure)")
    ax.set_title("Test chronologique : 25-31 mars 2025")
    ax.legend()
    fig.tight_layout()
    fig.savefig(figures / "model_comparison.png", dpi=120)
    plt.close(fig)

    hourly = evaluation.groupby("hour", as_index=False)[["actual", "prediction", "baseline_prediction"]].sum()
    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.plot(hourly.hour, hourly.actual, label="Réel", color="#4C78A8")
    ax.plot(hourly.hour, hourly.prediction, label="Modèle final", color="#54A24B")
    ax.plot(hourly.hour, hourly.baseline_prediction, label="Baseline", color="#9D9D9D", linestyle="--")
    ax.set_ylabel("Courses totales / heure")
    ax.set_title("Évaluation sur la dernière semaine de mars (toutes zones)")
    ax.legend()
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(figures / "test_week.png", dpi=120)
    plt.close(fig)
    LOG.info("figures écrites dans %s", figures)
    return figures

if __name__ == "__main__":
    run()
