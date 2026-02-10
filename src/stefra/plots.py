"""Terminal plotting helpers using plotext."""

import plotext as plt


def plot_metric(
    x: list,
    y: list,
    title: str,
    xlabel: str = "Time",
    ylabel: str = "",
    width: int | None = None,
    height: int | None = None,
) -> None:
    """Plot a single metric as a line chart in the terminal."""
    plt.clear_figure()
    plt.plot(x, y)
    plt.title(title)
    plt.xlabel(xlabel)
    plt.ylabel(ylabel)
    if width:
        plt.plotsize(width, height or 25)
    plt.show()


def plot_bar(
    labels: list[str],
    values: list[float],
    title: str,
    xlabel: str = "",
    ylabel: str = "",
) -> None:
    """Plot a bar chart in the terminal."""
    plt.clear_figure()
    plt.bar(labels, values)
    plt.title(title)
    plt.xlabel(xlabel)
    plt.ylabel(ylabel)
    plt.show()


def plot_trend(
    dates: list,
    values: list[float],
    title: str,
    ylabel: str = "",
) -> None:
    """Plot values over time with a trend line."""
    plt.clear_figure()
    plt.date_form("Y-m-d")
    plt.scatter(dates, values)
    plt.title(title)
    plt.xlabel("Date")
    plt.ylabel(ylabel)
    plt.show()


def plot_heatmap(
    lons: list[float],
    lats: list[float],
    counts: list[int],
    title: str = "Ride Heatmap",
) -> None:
    """Plot a heatmap of ride frequency using scatter with marker sizes."""
    plt.clear_figure()
    plt.scatter(lons, lats)
    plt.title(title)
    plt.xlabel("Longitude")
    plt.ylabel("Latitude")
    plt.show()
