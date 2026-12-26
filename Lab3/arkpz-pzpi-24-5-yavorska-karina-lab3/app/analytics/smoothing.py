"""Noise suppression for sensor series: Hampel outlier filter and EMA.

A single spike of a capacitive sensor must not start a watering, so the
series is first cleaned from outliers and then smoothed, formula (2)::

    s_k = α · x_k + (1 − α) · s_(k−1)
"""

from statistics import median

# Scale factor that makes MAD a consistent estimate of the standard deviation.
MAD_TO_SIGMA = 1.4826


def ema(values: list[float], alpha: float) -> list[float]:
    """Exponential moving average; the first value starts the series."""
    if not 0 < alpha <= 1:
        raise ValueError("alpha must be in (0, 1]")
    smoothed: list[float] = []
    for value in values:
        previous = smoothed[-1] if smoothed else value
        smoothed.append(alpha * value + (1 - alpha) * previous)
    return smoothed


def hampel_filter(
    values: list[float], half_window: int = 3, n_sigmas: float = 3.0, min_scale: float = 0.5
) -> list[float]:
    """Replace points far from the local median by that median.

    A point is an outlier when ``|x − median| > n_sigmas · 1.4826 · max(MAD, min_scale)``
    inside a window of ``2·half_window + 1`` points. ``min_scale`` (the sensor
    resolution, %) keeps the test meaningful when most values are equal and MAD is 0.
    """
    cleaned = list(values)
    for index in range(len(values)):
        window = values[max(0, index - half_window) : index + half_window + 1]
        center = median(window)
        mad = median(abs(item - center) for item in window)
        if abs(values[index] - center) > n_sigmas * MAD_TO_SIGMA * max(mad, min_scale):
            cleaned[index] = center
    return cleaned


def smooth_series(values: list[float], alpha: float) -> list[float]:
    """Outlier filter followed by EMA: the pipeline used by the services."""
    return ema(hampel_filter(values), alpha) if values else []
