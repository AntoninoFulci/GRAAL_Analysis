"""Publication-style experimental Figure 4 layout."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
import numpy as np

from graal_common.physics.beam_profiles import get_beam_profile
from observable_extraction.io.root_output import OutputPoint
from observable_extraction.plotting.azimuth import label_azimuth_policy


PAIR_COLUMNS = (
    ("p_pi0", r"$p\pi^0$"),
    ("p_eta", r"$p\eta$"),
    ("eta_pi0", r"$\eta\pi^0$"),
)

PHI_BIN_MARKERS = {8: "o", 12: "s", 16: "^"}


def _analysis_legend_handles(points, *, label="Questa analisi", color="black"):
    bins = sorted({item.phi_bins for item in points if item.phi_bins in PHI_BIN_MARKERS})
    handles = [Line2D([], [], marker=PHI_BIN_MARKERS[count], color=color,
                      linestyle="none", label=f"{label}: {count} bin φ")
               for count in bins]
    if any(item.phi_bins not in PHI_BIN_MARKERS for item in points):
        handles.append(Line2D([], [], marker="o", color=color, linestyle="none",
                              label=label))
    if any(item.point.diagnostics.used_fallback for item in points):
        handles.append(Line2D([], [], marker="o", color=color, linestyle="none",
                              markerfacecolor="none", label=(f"{label}: " if label != "Questa analisi" else "")
                              + "Fit fallback (simbolo vuoto)"))
    return handles


def _figure_legend(figure, handles):
    # Keep one legend in a dedicated bottom margin, separate from the suptitle.
    for legend in list(figure.legends):
        legend.remove()
    if handles:
        figure.legend(handles=handles, loc="outside lower center",
                      ncol=min(4, len(handles)), fontsize=9)


@dataclass(frozen=True)
class PublishedPoint:
    pair: str
    energy_bin: int
    mass_gev: float
    sigma: float
    stat_low: float
    stat_high: float


@dataclass(frozen=True)
class EnergyRow:
    profile: str
    energy_bin: int
    low_gev: float
    high_gev: float


def profile_energy_rows(profile_name: str, energy_edges=None) -> tuple[EnergyRow, ...]:
    profile = get_beam_profile(profile_name)
    edges = profile.energy_edges_gev if energy_edges is None else energy_edges
    return tuple(
        EnergyRow(profile.name, index, low, high)
        for index, (low, high) in enumerate(
            zip(edges[:-1], edges[1:])
        )
    )


def combined_energy_rows() -> tuple[EnergyRow, ...]:
    return profile_energy_rows("vis") + profile_energy_rows("uv")


def load_published_points(path: Path) -> tuple[PublishedPoint, ...]:
    with Path(path).open(newline="", encoding="utf-8") as source:
        return tuple(
            PublishedPoint(
                pair=row["pair"],
                energy_bin=int(row["energy_bin"]),
                mass_gev=float(row["mass_gev"]),
                sigma=float(row["sigma"]),
                stat_low=float(row["stat_low"]),
                stat_high=float(row["stat_high"]),
            )
            for row in csv.DictReader(source)
        )


def _energy_label(row: EnergyRow) -> str:
    def format_edge(value: float) -> str:
        if abs(value - round(value, 2)) > 1e-12:
            return f"{value:.4f}"
        return f"{value:.2f}"

    return (
        "$\\Sigma$\n"
        + rf"${format_edge(row.low_gev)}\leq E_\gamma\leq "
        + rf"{format_edge(row.high_gev)}$ GeV"
    )


def uncertainty_bar_label(points):
    kinds = {item.uncertainty_kind for item in points}
    if kinds == {"conditional_statistical"}:
        return "Bars: conditional statistical (asymmetric intervals retained)"
    if "background_propagated_unclassified" in kinds:
        return "Bars: propagated observed/background/fraction errors; classification pending"
    return "Bars: stored stat_low/stat_high; classification unresolved"


def _same_energy_interval(first, second):
    return (abs(first.low_gev - second.low_gev) < 1e-12
            and abs(first.high_gev - second.high_gev) < 1e-12)


def _points_in_row(points_by_profile, row, sample, estimator, overlay_profiles):
    return [
        (profile, item)
        for profile, points in points_by_profile.items()
        for item in points
        if item.sample == sample and item.estimator == estimator
        and (
            (abs(item.point.energy_low_gev - row.low_gev) < 1e-12
             and abs(item.point.energy_high_gev - row.high_gev) < 1e-12)
            if overlay_profiles else
            (profile == row.profile and item.point.energy_bin == row.energy_bin)
        )
    ]


def build_profile_figure4(
    points_by_profile: Mapping[str, Sequence[OutputPoint]],
    rows: Sequence[EnergyRow],
    *,
    sample: str = "raw_bdt",
    estimator: str = "ratio",
    overlay_profiles: bool = False,
    show_systematics: bool = False,
):
    if not rows:
        raise ValueError("at least one energy row is required")
    figure, axes = plt.subplots(
        len(rows),
        3,
        figsize=(11.0, 2.8 * len(rows) + 0.8),
        sharey=True,
        constrained_layout=True,
        squeeze=False,
    )
    row_points = [_points_in_row(points_by_profile, row, sample, estimator, overlay_profiles)
                  for row in rows]
    plotted = [item for points in row_points for _, item in points]
    subtitle = uncertainty_bar_label(plotted)
    if show_systematics:
        subtitle += "\nShaded: available systematic components (partial, provisional)"
    figure.suptitle(subtitle, fontsize=9)
    for row_index, row in enumerate(rows):
        profile_points = row_points[row_index]
        for column, (pair, title) in enumerate(PAIR_COLUMNS):
            axis = axes[row_index, column]
            selected = sorted(
                (
                    (profile, item)
                    for profile, item in profile_points
                    if item.point.pair == pair
                ),
                key=lambda entry: entry[1].point.mass_bin,
            )
            if selected:
                profiles = [profile for profile, _ in selected]
                selected = [item for _, item in selected]
                x = np.array(
                    [
                        0.5 * (item.point.mass_low_gev + item.point.mass_high_gev)
                        for item in selected
                    ]
                )
                y = np.array([item.point.sigma for item in selected])
                yerr = np.array(
                    [
                        [item.point.stat_low for item in selected],
                        [item.point.stat_high for item in selected],
                    ]
                )
                for index, item in enumerate(selected):
                    color = {"uv": "black", "vis": "tab:blue"}[profiles[index]] if overlay_profiles else "black"
                    if show_systematics and item.systematic_total > 0.0:
                        axis.add_patch(Rectangle(
                            (item.point.mass_low_gev, y[index] - item.systematic_total),
                            item.point.mass_high_gev - item.point.mass_low_gev,
                            2 * item.systematic_total, facecolor=color if overlay_profiles else "tab:blue", alpha=0.18,
                            edgecolor="none", zorder=1,
                        ))
                    axis.errorbar(
                        x[index],
                        y[index],
                        yerr=yerr[:, index:index + 1],
                        fmt=PHI_BIN_MARKERS.get(item.phi_bins, "o"),
                        color=color,
                        markerfacecolor="none" if item.point.diagnostics.used_fallback else color,
                        capsize=2,
                    )
            axis.axhline(0.0, color="0.75", linewidth=0.8)
            axis.set_ylim(-1.0, 1.0)
            axis.grid(alpha=0.15)
            if row_index == 0:
                axis.set_title(title)
            if column == 0:
                axis.set_ylabel(_energy_label(row))
            if row_index == len(rows) - 1:
                axis.set_xlabel(r"$M$ [GeV]")
    if overlay_profiles:
        handles = []
        for profile, color in (("uv", "black"), ("vis", "tab:blue")):
            points = [item for entries in row_points for name, item in entries if name == profile]
            handles.extend(_analysis_legend_handles(points, label=profile.upper(), color=color))
    else:
        handles = _analysis_legend_handles(plotted)
    _figure_legend(figure, handles)
    return figure, axes


def build_figure4(
    points: Sequence[OutputPoint],
    *,
    sample: str = "raw_bdt",
    estimator: str = "ratio",
    show_systematics: bool = False,
):
    return build_profile_figure4(
        {"uv": points},
        profile_energy_rows("uv"),
        sample=sample,
        estimator=estimator,
        show_systematics=show_systematics,
    )


def build_profile_figure4_comparison(
    points_by_profile: Mapping[str, Sequence[OutputPoint]],
    published_points: Sequence[PublishedPoint],
    rows: Sequence[EnergyRow],
    *,
    sample: str = "raw_bdt",
    estimator: str = "ratio",
    overlay_profiles: bool = False,
    show_systematics: bool = False,
):
    if overlay_profiles:
        # Equal intervals share a panel; different grids are never rebinned here.
        unique_rows = []
        for row in sorted(rows, key=lambda item: (item.low_gev, item.high_gev)):
            if not any(_same_energy_interval(row, other) for other in unique_rows):
                unique_rows.append(row)
        rows = unique_rows
    figure, axes = build_profile_figure4(
        points_by_profile,
        rows,
        sample=sample,
        estimator=estimator,
        overlay_profiles=overlay_profiles,
        show_systematics=show_systematics,
    )
    has_reference = False
    for row_index, row in enumerate(rows):
        if row.profile != "uv" and not overlay_profiles:
            continue
        reference_bin = next((candidate.energy_bin for candidate in profile_energy_rows("uv")
                              if _same_energy_interval(candidate, row)), None)
        if reference_bin is None:
            for axis in axes[row_index]:
                axis.text(0.03, 0.96, "Ajaka: nessun dato in questo intervallo",
                          transform=axis.transAxes, va="top", fontsize=8, color="0.4")
            continue
        for column, (pair, _) in enumerate(PAIR_COLUMNS):
            selected = sorted(
                (
                    point
                    for point in published_points
                    if point.pair == pair and point.energy_bin == reference_bin
                ),
                key=lambda point: point.mass_gev,
            )
            if not selected:
                continue
            has_reference = True
            axes[row_index, column].errorbar(
                [point.mass_gev for point in selected],
                [point.sigma for point in selected],
                yerr=np.array(
                    [
                        [point.stat_low for point in selected],
                        [point.stat_high for point in selected],
                    ]
                ),
                fmt="D",
                color="#d62728",
                markerfacecolor="white",
                markeredgewidth=1.0,
                markersize=4.5,
                capsize=2,
                label="Ajaka et al. (2008)",
            )
    handles = list(figure.legends[0].legend_handles) if figure.legends else []
    if has_reference:
        handles.append(Line2D([], [], marker="D", color="#d62728",
                              markerfacecolor="white", linestyle="none",
                              label="Ajaka et al. (2008)"))
    _figure_legend(figure, handles)
    return figure, axes


def build_figure4_comparison(
    points: Sequence[OutputPoint],
    published_points: Sequence[PublishedPoint],
    *,
    sample: str = "raw_bdt",
    estimator: str = "ratio",
    show_systematics: bool = False,
):
    return build_profile_figure4_comparison(
        {"uv": points},
        published_points,
        profile_energy_rows("uv"),
        sample=sample,
        estimator=estimator,
        show_systematics=show_systematics,
    )


def write_figure4_pdf(
    path: Path,
    points: Sequence[OutputPoint],
    *,
    sample: str = "raw_bdt",
    estimator: str = "ratio",
) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    figure, _ = build_figure4(points, sample=sample, estimator=estimator)
    try:
        figure.savefig(path)
    finally:
        plt.close(figure)


def write_profile_figure4_pdf(
    path: Path,
    points_by_profile: Mapping[str, Sequence[OutputPoint]],
    rows: Sequence[EnergyRow],
    *,
    sample: str = "raw_bdt",
    estimator: str = "ratio",
    azimuth_policy: str = "pair_sum",
) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    figure, _ = build_profile_figure4(
        points_by_profile,
        rows,
        sample=sample,
        estimator=estimator,
    )
    label_azimuth_policy(figure, azimuth_policy)
    try:
        figure.savefig(path)
    finally:
        plt.close(figure)


def write_figure4_comparison_pdf(
    path: Path,
    points: Sequence[OutputPoint],
    published_points: Sequence[PublishedPoint],
    *,
    sample: str = "raw_bdt",
    estimator: str = "ratio",
) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    figure, _ = build_figure4_comparison(
        points,
        published_points,
        sample=sample,
        estimator=estimator,
    )
    try:
        figure.savefig(path)
    finally:
        plt.close(figure)


def write_profile_figure4_comparison_pdf(
    path: Path,
    points_by_profile: Mapping[str, Sequence[OutputPoint]],
    published_points: Sequence[PublishedPoint],
    rows: Sequence[EnergyRow],
    *,
    sample: str = "raw_bdt",
    estimator: str = "ratio",
    overlay_profiles: bool = False,
    azimuth_policy: str = "pair_sum",
) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    figure, _ = build_profile_figure4_comparison(
        points_by_profile,
        published_points,
        rows,
        sample=sample,
        estimator=estimator,
        overlay_profiles=overlay_profiles,
    )
    label_azimuth_policy(figure, azimuth_policy)
    try:
        figure.savefig(path)
    finally:
        plt.close(figure)
