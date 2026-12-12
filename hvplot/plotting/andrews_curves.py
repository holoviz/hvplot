"""Andrews curves plot for visualizing multivariate data."""

import colorcet as cc
import holoviews as hv
import numpy as np
import pandas as pd

from ..backend_transforms import _transfer_opts_cur_backend
from ..util import with_hv_extension


@with_hv_extension
def andrews_curves(
    data,
    class_column,
    samples=200,
    alpha=0.5,
    width=600,
    height=300,
    cmap=None,
    colormap=None,
    **kwds,
):
    r"""
    Generate a plot of Andrews curves, for visualising clusters of
    multivariate data.

    Andrews curves have the functional form:

    .. math::
        f(t) = \\frac{x_1}{\\sqrt{2}} + x_2 \\sin(t) + x_3 \\cos(t) +
        x_4 \\sin(2t) + x_5 \\cos(2t) + \\cdots

    Where :math:`x` coefficients correspond to the values of each dimension
    and :math:`t` is linearly spaced between :math:`-\\pi` and :math:`+\\pi`.
    Each row of frame then corresponds to a single curve.

    Parameters
    ----------
    data : DataFrame
        Data to be plotted, preferably normalized to (0.0, 1.0)
    class_column : str
        Column name containing class names
    samples : int, optional
        Number of samples to draw. Default is 200.
    alpha : float, optional
        The transparency of the lines. Default is 0.5.
    cmap/colormap : str or colormap object, optional
        Colormap to use for groups. Default to Colorcet's ``glasbey_category10``.

    Returns
    -------
    obj : HoloViews object
        The HoloViews representation of the plot.

    See Also
    --------
    pandas.plotting.parallel_coordinates : matplotlib version of this routine

    Examples
    --------
    Basic Andrews curves plot

    This example shows how to create a simple Andrews curves plot from a dataframe with
    4 features and a categorical column.

    .. code-block:: python

        import hvplot
        import numpy as np
        import pandas as pd

        np.random.seed(42)
        n_samples = 50
        df = pd.DataFrame({
            'feature_1': np.random.normal(0, 1, n_samples),
            'feature_2': np.random.normal(5, 2, n_samples),
            'feature_3': np.random.normal(-2, 1, n_samples),
            'feature_4': np.random.normal(3, 1.5, n_samples),
            'class': np.random.choice(['A', 'B', 'C'], size=n_samples)  # target class for coloring
        })

        hvplot.plotting.andrews_curves(df, class_column='class')
    """
    t = np.linspace(-np.pi, np.pi, samples)
    vals = data.drop(class_column, axis=1).values.T

    curves = np.outer(vals[0] / np.sqrt(2), np.ones_like(t))
    for i in range(1, len(vals)):
        ft = ((i + 1) // 2) * t
        if i % 2 == 1:
            curves += np.outer(vals[i], np.sin(ft))
        else:
            curves += np.outer(vals[i], np.cos(ft))

    df = pd.DataFrame(
        {
            't': np.tile(t, curves.shape[0]),
            'sample': np.repeat(np.arange(curves.shape[0]), curves.shape[1]),
            'value': curves.ravel(),
            class_column: np.repeat(data[class_column], samples),
        }
    )

    labelled = ['x']
    options = {
        'Overlay': {'legend_limit': 5000},
        'Curve': dict(kwds, labelled=labelled, alpha=alpha, width=width, height=height, **kwds),
    }
    dataset = hv.Dataset(df)
    groups = dataset.to(hv.Curve, 't', 'value').overlay('sample').items()

    if cmap and colormap:
        raise TypeError('Only specify one of `cmap` and `colormap`.')
    cmap = cmap or colormap or cc.palette['glasbey_category10']
    colors = hv.plotting.util.process_cmap(cmap, categorical=True, ncolors=len(groups))

    el = hv.Overlay(
        [
            curve.relabel(k).options('Curve', color=c, backend='bokeh')
            for c, (k, v) in zip(colors, groups, strict=True)
            for curve in v
        ]
    ).options(options, backend='bokeh')
    el = _transfer_opts_cur_backend(el)
    return el
