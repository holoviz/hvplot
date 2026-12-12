"""hvPlot and hvPlotTabular, the main entrypoints to the hvPlot API."""

import itertools
from collections import defaultdict

import param
from packaging.version import Version

try:
    import panel as pn

    panel_available = True
except ImportError:
    panel_available = False

from ..converter import HoloViewsConverter
from ..util import is_list_like, process_dynamic_args

# Color palette for examples: https://www.color-hex.com/color-palette/1018056
# light green: #55a194
# Dark green: #3b7067
# Blue: #1e85f7
# Orange: #f8b014
# Red: #f16a6f


class hvPlotBase:
    """
    Internal base class.

    Concrete subclasses must implement plotting methods (e.g. `line`, `scatter`, `image`).
    A plotting method must call `self` which will effectively create a HoloViewsConverter
    and call it to return a HoloViews object.

    Concrete subclasses are meant to be mounted onto a datastructure property, e.g.:

    ```
    _patch_plot = lambda self: hvPlotTabular(self)
    _patch_plot.__doc__ = hvPlotTabular.__call__.__doc__
    plot_prop = property(_patch_plot)
    setattr(pd.DataFrame, 'hvplot', plot_prop)
    ```
    """

    __all__ = []

    def __init__(self, data, custom_plots=None, **metadata):
        custom_plots = custom_plots or {}
        if 'query' in metadata:
            data = data.query(metadata.pop('query'))
        if 'sel' in metadata:
            data = data.sel(**metadata.pop('sel'))
        if 'isel' in metadata:
            data = data.isel(**metadata.pop('isel'))
        self._data = data
        self._plots = custom_plots
        self._metadata = metadata

    def __call__(self, x=None, y=None, kind=None, **kwds):
        """Create a plot of the given kind."""
        # Convert an array-like to a list
        x = list(x) if is_list_like(x) else x
        y = list(y) if is_list_like(y) else y

        if isinstance(kind, str) and kind not in self.__all__:
            raise NotImplementedError(f"kind='{kind}' for data of type {type(self._data)}")

        if isinstance(kind, str) and kind == 'explorer':
            return self.explorer(x=x, y=y, **kwds)

        if panel_available:
            panel_args = ['widgets', 'widget_location', 'widget_layout', 'widget_type']
            panel_dict = {}
            for k in panel_args:
                if k in kwds:
                    panel_dict[k] = kwds.pop(k)
            dynamic, arg_deps, arg_names = process_dynamic_args(x, y, kind, **kwds)
            if dynamic or arg_deps:

                @pn.depends(*arg_deps, **dynamic)
                def callback(*args, **dyn_kwds):
                    xd = dyn_kwds.pop('x', x)
                    yd = dyn_kwds.pop('y', y)
                    kindd = dyn_kwds.pop('kind', kind)

                    combined_kwds = dict(kwds, **dyn_kwds)
                    fn_args = defaultdict(list)
                    for name, arg in zip(arg_names, args, strict=True):
                        fn_args[(name, kwds[name])].append(arg)
                    for (name, fn), fargs in fn_args.items():
                        combined_kwds[name] = fn(*fargs)
                    plot = self._get_converter(xd, yd, kindd, **combined_kwds)(kindd, xd, yd)
                    return pn.panel(plot, **panel_dict)

                return pn.panel(callback)
            if panel_dict:
                plot = self._get_converter(x, y, kind, **kwds)(kind, x, y)
                return pn.panel(plot, **panel_dict)

        return self._get_converter(x, y, kind, **kwds)(kind, x, y)

    def _get_converter(self, x=None, y=None, kind=None, **kwds):
        params = dict(self._metadata, **kwds)
        x = x or params.pop('x', None)
        y = y or params.pop('y', None)
        kind = kind or params.pop('kind', None)
        return HoloViewsConverter(self._data, x, y, kind=kind, **params)

    def __dir__(self):
        """List default attributes and custom defined plots."""
        dirs = super().__dir__()
        return sorted(list(dirs) + list(self._plots))

    def __getattribute__(self, name):
        """Expose user defined subplots as attributes."""
        plots = object.__getattribute__(self, '_plots')
        if name in plots:
            plot_opts = plots[name]
            if 'kind' in plot_opts and name in HoloViewsConverter._kind_mapping:
                param.main.param.warning(
                    'Custom options for existing plot types should not '
                    "declare the 'kind' argument. The .{} plot method "
                    'was unexpectedly customized with kind={!r}.'.format(plot_opts['kind'], name)
                )
                plot_opts['kind'] = name
            return hvPlotBase(self._data, **dict(self._metadata, **plot_opts))
        return super().__getattribute__(name)

    def explorer(self, x=None, y=None, **kwds):
        """
        The `explorer` plot allows you to interactively explore your data.

        Reference: https://hvplot.holoviz.org/ref/api/manual/hvplot.hvPlot.explorer.html

        Parameters
        ----------
        x : str, optional
            The coordinate variable along the x-axis
        y : str, optional
            The coordinate variable along the y-axis
        **kwds : optional
            Additional keywords arguments typically passed to hvplot's call.

        Returns
        -------
        The corresponding explorer type based on data, e.g. hvplot.ui.hvDataFrameExplorer.
        """
        from ..ui import explorer as ui_explorer

        return ui_explorer(self._data, x=x, y=y, **kwds)


class hvPlotTabular(hvPlotBase):
    """
    The plotting method: `df.hvplot(...)` creates a plot similarly to the familiar Pandas
    `df.plot` method.

    For more detailed options use a specific plotting method, e.g. `df.hvplot.line`.

    Reference: https://hvplot.holoviz.org/ref/api/index.html

    Plotting options: https://hvplot.holoviz.org/ref/plotting_options/index.html

    Parameters
    ----------
    x : str, optional
        Field name(s) to draw x-positions from. If not specified, the index is
        used.
    y : str or list, optional
        Field name(s) to draw y-positions from. If not specified, all numerical
        fields are used.
    kind : str, optional
        The kind of plot to generate, e.g. 'area', 'bar', 'line', 'scatter' etc. To see the
        available plots run `print(df.hvplot.__all__)`.
    **kwds : optional
        Additional keywords arguments are documented in :ref:`plot-options`.


    Returns
    -------
    A Holoviews object. You can `print` the object to study its composition and run

    .. code-block:: python

        import holoviews as hv
        hv.help(the_holoviews_object)

    to learn more about its parameters and options.

    Examples
    --------

    .. code-block:: python

        import pandas as pd
        import hvplot.pandas

        df = pd.DataFrame(
            {
                "actual": [100, 150, 125, 140, 145, 135, 123],
                "forecast": [90, 160, 125, 150, 141, 141, 120],
                "numerical": [1.1, 1.9, 3.2, 3.8, 4.3, 5.0, 5.5],
                "date": pd.date_range("2022-01-03", "2022-01-09"),
                "string": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
            },
        )
        line = df.hvplot.line(
            x="numerical",
            y=["actual", "forecast"],
            ylabel="value",
            legend="bottom",
            height=500,
            color=["steelblue", "teal"],
            alpha=0.7,
            line_width=5,
        )
        line

    You can can add *markers* to a `line` plot by overlaying with a `scatter` plot.

    .. code-block:: python

        markers = df.hvplot.scatter(
            x="numerical", y=["actual", "forecast"], color=["#f16a6f", "#1e85f7"], size=50
        )
        line * markers

    Please note that you can pass widgets or reactive functions as arguments instead of
    literal values, c.f. https://hvplot.holoviz.org/user_guide/Widgets.html.
    """

    __all__ = [
        'line',
        'step',
        'scatter',
        'area',
        'errorbars',
        'ohlc',
        'heatmap',
        'hexbin',
        'bivariate',
        'bar',
        'barh',
        'box',
        'violin',
        'hist',
        'kde',
        'density',
        'table',
        'dataset',
        'points',
        'vectorfield',
        'polygons',
        'paths',
        'labels',
        'explorer',
    ]

    def line(self, x=None, y=None, **kwds):
        """
        Create a line plot that connects data points with continuous curves.

        A line plot displays data as a series of data points connected by
        straight line segments. It is commonly used to visualize trends and
        changes over continuous variables such as time.

        Reference: https://hvplot.holoviz.org/ref/api/manual/hvplot.hvPlot.line.html

        Plotting options: https://hvplot.holoviz.org/ref/plotting_options/index.html

        Parameters
        ----------
        x : str, optional
            Field name(s) to draw x-positions from. If not specified, the index is
            used. Can refer to continuous and categorical data.
        y : str or list of str, optional
            Field name(s) to draw y-positions from. If not specified, all numerical
            fields are used.
        by : str or list of str, optional
            A single column or list of columns to group by. All the subgroups are visualized.
        groupby : str or list of str, optional
            A single field or list of fields to group and filter by. Adds one or more widgets to
            select the subgroup(s) to visualize.
        color : str or list of str, optional.
            The color for each of the series. Possible values are:

            A single color string referred to by name, RGB or RGBA code, for instance 'red' or
            '#a98d19.

            A sequence of color strings referred to by name, RGB or RGBA code, which will be used
            for each series recursively. For instance ['green','yellow'] each field's line will be
            filled in green or yellow, alternatively. If there is only a single series to be
            plotted, then only the first color from the color list will be used.
        **kwds : optional
            Additional keyword arguments documented in :ref:`plot-options`.
            Run ``hvplot.help('line')`` for the full method documentation.

        Returns
        -------
        :class:`holoviews:holoviews.element.Curve` or Panel object
            A HoloViews Curve element or Panel object if using Panel widgets.
            You can ``print`` the object to study its composition and run:

            .. code-block:: python

                import holoviews as hv
                hv.help(the_holoviews_object)

            to learn more about its parameters and options.

        References
        ----------
        - Bokeh: https://docs.bokeh.org/en/latest/docs/reference/models/glyphs/line.html
        - HoloViews: https://holoviews.org/reference/elements/bokeh/Curve.html
        - Pandas: https://pandas.pydata.org/docs/reference/api/pandas.DataFrame.plot.line.html
        - Plotly: https://plotly.com/python/line-charts/
        - Matplotlib: https://matplotlib.org/stable/api/_as_gen/matplotlib.pyplot.plot.html
        - Seaborn: https://seaborn.pydata.org/generated/seaborn.lineplot.html
        - Wiki: https://en.wikipedia.org/wiki/Line_chart

        Examples
        --------
        Basic line plot

        This example shows how to create a simple line plot.

        .. code-block:: python

            import hvplot.pandas  # noqa
            import pandas as pd

            df = pd.DataFrame({"x": [0, 1, 2, 3], "y": [0, 1, 4, 9]})

            df.hvplot.line(x="x", y="y")
        """
        return self(x, y, kind='line', **kwds)

    def step(self, x=None, y=None, where='mid', **kwds):
        """
        Create a step plot that connects data points with piece-wise constant curves.

        A step plot displays data using horizontal and vertical line segments,
        creating a stepped appearance. It is useful for visualizing discrete
        changes in data values over continuous intervals.

        Reference: https://hvplot.holoviz.org/ref/api/manual/hvplot.hvPlot.step.html

        Plotting options: https://hvplot.holoviz.org/ref/plotting_options/index.html

        Parameters
        ----------
        x : str, optional
            Field name(s) to draw x-positions from. If not specified, the index is
            used. Must refer to continuous data, not categorical data.
        y : str or list of str, optional
            Field name(s) to draw y-positions from. If not specified, all numerical
            fields are used.
        by : str or list of str, optional
            Field name(s) to group by. All subgroups are visualized separately.
        groupby : str or list of str, optional
            Field name(s) to group and filter by. Adds one or more widgets to
            select the subgroup(s) to visualize.
        where : {'mid', 'pre', 'post'}, default 'mid'
            Controls the transition point of the step along the x-axis:

            - 'mid': Steps are centered on x values
            - 'pre': Steps extend left from x values
            - 'post': Steps extend right from x values
        color : str or list of str, optional
            Color(s) for the step series. Can be:

            - A single color string (name, RGB, or RGBA code), e.g., 'red' or '#a98d19'
            - A sequence of color strings used recursively for each series
        **kwds : optional
            Additional keyword arguments documented in :ref:`plot-options`.
            Run ``hvplot.help('step')`` for the full method documentation.

        Returns
        -------
        :class:`holoviews:holoviews.element.Curve` or Panel object
            A HoloViews Curve element or Panel object if using Panel widgets.
            You can ``print`` the object to study its composition and run:

            .. code-block:: python

                import holoviews as hv
                hv.help(the_holoviews_object)

            to learn more about its parameters and options.

        References
        ----------
        - Bokeh: https://docs.bokeh.org/en/latest/docs/reference/models/glyphs/step.html
        - HoloViews: https://holoviews.org/gallery/demos/bokeh/step_chart.html
        - Pandas: https://pandas.pydata.org/docs/reference/api/pandas.DataFrame.plot.line.html
          (use `draw_style='step'`)
        - Plotly: https://plotly.com/python/line-charts/ (See the Interpolation Section)
        - Matplotlib: https://matplotlib.org/stable/api/_as_gen/matplotlib.pyplot.step.html

        Examples
        --------
        Basic step plot

        .. code-block:: python

            import hvplot.pandas  # noqa
            import pandas as pd

            df = pd.DataFrame({"y": [0, 1, 4, 2]})

            df.hvplot.step()
        """
        return self(x, y, kind='step', where=where, **kwds)

    def scatter(self, x=None, y=None, **kwds):
        """
        Create a scatter plot that displays data points as markers in 2D space.

        A scatter plot uses individual markers to represent data points, making it
        ideal for exploring relationships between two continuous variables and
        identifying patterns, correlations, or outliers in the data.

        Reference: https://hvplot.holoviz.org/ref/api/manual/hvplot.hvPlot.scatter.html

        Plotting options: https://hvplot.holoviz.org/ref/plotting_options/index.html

        Parameters
        ----------
        x : str, optional
            Field name(s) to draw x-positions from. If not specified, the index is
            used. Can refer to continuous and categorical data.
        y : str or list of str, optional
            Field name(s) to draw y-positions from. If not specified, all numerical
            fields are used.
        marker : str, optional
            The marker shape. Options depend on the plotting backend:

            - Bokeh: 'circle' (default), 'dot', 'cross', 'x', 'square', etc.
              See https://docs.bokeh.org/en/latest/docs/examples/basic/scatters/markertypes.html
              for the complete list of Bokeh markers.
            - Matplotlib: 's' (square), 'x' (cross), '+', 'o' (circle), etc.
              See https://matplotlib.org/stable/api/markers_api.html
              for the complete list of Matplotlib markers.
        c : str, optional
            Field name to color markers by, or a single color name. Alias for ``color``.
        s : int, optional
            Size of the markers. Also available as 'size'.
        scale : float, default 1.0
            Scaling factor to apply to marker sizing.
        logz : bool, default False
            Whether to apply log scaling to the color axis.
        **kwds : optional
            Additional keyword arguments documented in :ref:`plot-options`.
            Run ``hvplot.help('scatter')`` for the full method documentation.

        Returns
        -------
        :class:`holoviews:holoviews.element.Scatter` or Panel object
            A HoloViews Scatter element or Panel object if using Panel widgets.
            You can ``print`` the object to study its composition and run:

            .. code-block:: python

                import holoviews as hv
                hv.help(the_holoviews_object)

            to learn more about its parameters and options.

        See Also
        --------
        :meth:`points` : Points plot for 2D coordinate visualization.

        References
        ----------
        - Bokeh: https://docs.bokeh.org/en/latest/docs/examples/basic/scatters/color_scatter.html
        - HoloViews: https://holoviews.org/reference/elements/matplotlib/Scatter.html
        - Pandas: https://pandas.pydata.org/docs/reference/api/pandas.DataFrame.plot.scatter.html
        - Plotly: https://plotly.com/python/line-and-scatter/
        - Matplotlib:  https://matplotlib.org/stable/api/_as_gen/matplotlib.pyplot.scatter.html
        - Seaborn: https://seaborn.pydata.org/generated/seaborn.scatterplot.html
        - Wiki: https://en.wikipedia.org/wiki/Scatter_plot

        Examples
        --------
        Scatter plots are useful for exploring relationships, distributions, and
        potential correlations between numeric variables.

        Basic scatter plot

        This example shows how to create a simple scatter plot.

        .. code-block:: python

            import hvplot.pandas  # noqa
            import pandas as pd

            df = pd.DataFrame({"x": [0, 1, 2, 3], "y": [0, 1, 4, 9]})

            df.hvplot.scatter(x="x", y="y")
        """
        return self(x, y, kind='scatter', **kwds)

    def area(self, x=None, y=None, y2=None, stacked=None, **kwds):
        """
        Create an area plot that fills the region between curves and axes.

        An area plot displays quantitative data by filling the area between a curve
        and the axis (or between two curves). It is useful for showing cumulative
        totals, part-to-whole relationships, and trends over continuous data.

        Reference: https://hvplot.holoviz.org/ref/api/manual/hvplot.hvPlot.area.html

        Plotting options: https://hvplot.holoviz.org/ref/plotting_options/index.html

        Parameters
        ----------
        x : str, optional
            Field name(s) to draw x-positions from. If not specified, the index is
            used. Can refer to continuous and categorical data.
        y : str, optional
            Field name for the primary y-positions that define the area boundary.
        y2 : str, optional
            Field name for secondary y-positions. When specified, the area is
            filled between ``y`` and ``y2`` curves.
        stacked : bool, optional
            Whether to stack multiple areas on top of each other. When False,
            areas are overlaid with transparency. Defaults to True, or to False
            when ``y2`` is specified; passing True together with ``y2`` is an
            error.
        **kwds : optional
            Additional keyword arguments documented in :ref:`plot-options`.
            Run ``hvplot.help('area')`` for the full method documentation.

        Returns
        -------
        :class:`holoviews:holoviews.element.Area` or Panel object
            A HoloViews Area element or Panel object if using Panel widgets.
            You can ``print`` the object to study its composition and run:

            .. code-block:: python

                import holoviews as hv
                hv.help(the_holoviews_object)

            to learn more about its parameters and options.

        References
        ----------
        - Bokeh: https://docs.bokeh.org/en/latest/docs/user_guide/basic/areas.html#directed-areas
        - HoloViews: https://holoviews.org/reference/elements/matplotlib/Area.html
        - Pandas: https://pandas.pydata.org/docs/reference/api/pandas.DataFrame.plot.area.html
        - Plotly: https://plotly.com/python/filled-area-plots/
        - Matplotlib:  https://matplotlib.org/stable/gallery/lines_bars_and_markers/fill_between_demo.html
        - Wiki: https://en.wikipedia.org/wiki/Area_chart

        Examples
        --------
        Simple area plot

        .. code-block:: python

            import hvplot.pandas  # noqa
            import pandas as pd

            df = pd.DataFrame({"x": [0, 1, 2, 3], "y": [0, 1, 4, 9]})

            df.hvplot.area(x="x", y="y")
        """
        if 'alpha' not in kwds and stacked is False:
            kwds['alpha'] = 0.5
        if stacked is None:
            stacked = y2 is None
        return self(x, y, y2=y2, kind='area', stacked=stacked, **kwds)

    def errorbars(self, x=None, y=None, yerr1=None, yerr2=None, **kwds):
        """
        Create error bars showing data variability.

        Error bars provide a visual indicator for the variability of the plotted data on a graph.
        They are usually overlaid with other plots such as ``scatter``, ``line``, or ``bar`` plots
        to indicate the variability.

        Reference: https://hvplot.holoviz.org/ref/api/manual/hvplot.hvPlot.errorbars.html

        Plotting options: https://hvplot.holoviz.org/ref/plotting_options/index.html

        Parameters
        ----------
        x : str, optional
            Field name to draw the x-position from. If not specified, the index is
            used. Can refer to continuous and categorical data.
        y : str, optional
            Field name to draw the y-position from.
        yerr1 : str, optional
            Field name to draw symmetric / negative errors from.
        yerr2 : str, optional
            Field name to draw positive errors from.
        **kwds : optional
            Additional keyword arguments are documented in :ref:`plot-options`.
            Run ``hvplot.help('errorbars')`` for the full method documentation.

        Returns
        -------
        :class:`holoviews:holoviews.element.ErrorBars` or Panel object
            A HoloViews ErrorBars element or Panel object if using Panel widgets.
            You can `print` the object to study its composition and run:

            .. code-block:: python

                import holoviews as hv
                hv.help(the_holoviews_object)

            to learn more about its parameters and options.

        References
        ----------
        - Bokeh: https://docs.bokeh.org/en/latest/docs/examples/basic/annotations/whisker.html
        - HoloViews: https://holoviews.org/reference/elements/bokeh/ErrorBars.html
        - Matplotlib: https://matplotlib.org/stable/api/_as_gen/matplotlib.pyplot.errorbar.html
        - Pandas: https://pandas.pydata.org/docs/user_guide/visualization.html#visualization-errorbars
        - Plotly: https://plotly.com/python/error-bars/
        - Wikipedia: https://en.wikipedia.org/wiki/Error_bar

        Examples
        --------
        Basic error bars plot

        Error bars are usually overlaid on another plot using the ``*`` operator. We set
        ``yerr1`` to a variable. When only ``yerr1`` is set and not ``yerr2``, it is
        displayed as the symmetric error.

        .. code-block:: python

            import hvplot.pandas  # noqa
            import pandas as pd

            df = pd.DataFrame({"x": range(1, 4), "y": [1, 3, 2], "yerr": [0.2, 0.8, 0.5]})

            df.hvplot.scatter(x="x", y="y") *\
            df.hvplot.errorbars(x="x", y="y", yerr1="yerr")
        """
        return self(x, y, kind='errorbars', yerr1=yerr1, yerr2=yerr2, **kwds)

    def ohlc(self, x=None, y=None, **kwds):
        """
        Create an OHLC plot for financial data visualization.

        The OHLC plot visualizes the open, high, low, and close prices of stocks and other assets.

        Reference: https://hvplot.holoviz.org/ref/api/manual/hvplot.hvPlot.ohlc.html

        Plotting options: https://hvplot.holoviz.org/ref/plotting_options/index.html

        Parameters
        ----------
        x : str, optional
            Field name to draw x coordinates from. If not specified, the index is used. Normally
            refers to date values.
        y : list or tuple, optional
            Field names of the OHLC fields. Default is ["open", "high", "low", "close"].
        bar_width : float, optional
            Bar width. Default is 0.5.
        line_color : str, optional
            The line color. Default is black.
        pos_color : str, optional
            The color indicating a positive change. Default is green.
        neg_color : str, optional
            The color indicating a negative change. Default is red.
        **kwds : optional
            Additional keyword arguments are documented in :ref:`plot-options`.
            Run ``hvplot.help('ohlc')`` for the full method documentation.

        Returns
        -------
        :class:`holoviews:holoviews.element.Rectangles` or Panel object
            You can `print` the object to study its composition and run:

            .. code-block:: python

                import holoviews as hv
                hv.help(the_holoviews_object)

            to learn more about its parameters and options.

        References
        ----------
        - Bokeh: https://docs.bokeh.org/en/latest/docs/examples/topics/timeseries/candlestick.html
        - Matplotlib: https://www.statology.org/matplotlib-python-candlestick-chart/
        - Plotly: https://plotly.com/python/ohlc-charts/
        - Wikipedia: https://en.wikipedia.org/wiki/Candlestick_chart

        Examples
        --------
        This example shows how to create a simple candlestick-style ``ohlc`` plot with a
        dummy dataset.

        .. code-block:: python

            import hvplot.pandas  # noqa
            import pandas as pd

            df = pd.DataFrame({
                "open": [100, 101, 102],
                "high": [104, 105, 110],
                "low": [94, 97, 99],
                "close": [101, 99, 103],
            }, index=pd.date_range("2024-01-01", periods=3, freq="1D"))

            df.hvplot.ohlc()
        """
        return self(kind='ohlc', x=x, y=y, **kwds)

    def heatmap(self, x=None, y=None, C=None, colorbar=True, logz=False, **kwds):
        """
        Create a heatmap from tabular data.

        A heatmap visualizes tabular data indexed by two key dimensions as a grid of colored
        values. This allows spotting correlations in multivariate data and provides a high-level
        overview of how the two variables are plotted. The data can either be shaped as a 2-D array
        (in which case no aggregate will be computed) or as a set of two axis variables and one
        aggregation variable (on which an aggregation is computed).

        Reference: https://hvplot.holoviz.org/ref/api/manual/hvplot.hvPlot.heatmap.html

        Plotting options: https://hvplot.holoviz.org/ref/plotting_options/index.html

        Parameters
        ----------
        x : str, optional
            Field name to draw x-positions from. In the data as an array
            case, setting x to None assumes drawing x labels from the column names,
            which can be explicitly declared by setting x to ``'columns'``.
            Can refer to continuous and categorical data.
        y : str, optional
            Field name to draw y-positions from. In the data as an array
            case, setting y to None assumes drawing y labels from the index,
            which can be explicitly declared by setting y to ``'index'`` or
            to the index name. Can refer to continuous and categorical data.
        C : str, optional
            Field to draw heatmap color from. If not specified a simple count will be used.
        colorbar : bool, default True
            Whether to display a colorbar.
        logz : bool, default False
            Whether to apply log scaling to the z-axis.
        reduce_function : function, optional
            Function to compute statistics for heatmap, for example ``np.mean``.
            If omitted, no aggregation is applied and duplicate values are dropped.
        **kwds : optional
            Additional keyword arguments are documented in :ref:`plot-options`.
            Run ``hvplot.help('heatmap')`` for the full method documentation.

        Returns
        -------
        :class:`holoviews:holoviews.element.HeatMap` or Panel object
            A HoloViews HeatMap element or Panel object if using Panel widgets.
            You can `print` the object to study its composition and run:

            .. code-block:: python

                import holoviews as hv
                hv.help(the_holoviews_object)

            to learn more about its parameters and options.

        See Also
        --------
        :meth:`hexbin` : Hexbin plot for dense data visualization.
        :meth:`bivariate` : 2D KDE plot.

        References
        ----------
        - Bokeh: https://docs.bokeh.org/en/latest/docs/examples/topics/categorical/heatmap_unemployment.html
        - HoloViews: https://holoviews.org/reference/elements/bokeh/HeatMap.html
        - Matplotlib: https://matplotlib.org/stable/gallery/images_contours_and_fields/image_annotated_heatmap.html
        - Plotly: https://plotly.com/python/heatmaps/
        - Wiki: https://en.wikipedia.org/wiki/Heat_map

        Examples
        --------
        Heatmaps are ideal for visualizing values across two dimensions as a color-coded
        matrix. They are commonly used for temporal data, correlation grids, and density
        summaries.

        Basic heatmap plot with aggregation

        The ``heatmap`` plot can aggregate the data when provided in long form.

        .. code-block:: python

            import hvplot.pandas  # noqa
            import numpy as np
            import pandas as pd

            df = pd.DataFrame({
                "cat1": ["A", "A", "A", "B", "B", "B"],
                "cat2": ["X", "X", "Y", "Y", "Y", "Y"],
                "values": [1, 2, 3, 4, 5, 6],
            })

            df.hvplot.heatmap(x="cat1", y="cat2", C="values", reduce_function=np.mean)
        """
        return self(x, y, kind='heatmap', C=C, colorbar=colorbar, logz=logz, **kwds)

    def hexbin(
        self,
        x=None,
        y=None,
        C=None,
        colorbar=True,
        gridsize=50,
        logz=False,
        min_count=None,
        **kwds,
    ):
        """
        Create a hexbin plot for dense data visualization.

        The hexbin plot uses hexagons to split the area into several parts and attribute a color
        to it, offering a straightforward method for plotting dense data.

        Reference: https://hvplot.holoviz.org/ref/api/manual/hvplot.hvPlot.hexbin.html

        Plotting options: https://hvplot.holoviz.org/ref/plotting_options/index.html

        Parameters
        ----------
        x : str, optional
            Field name to draw x coordinates from. If not specified, the index is used.
        y : str
            Field name to draw y-positions from.
        C : str, optional
            Field to draw hexbin color from. If not specified a simple count will be used.
        colorbar : bool, default True
            Whether to display a colorbar.
        reduce_function : function, optional
            Function to compute statistics for hexbins, for example ``np.mean``.
            Default aggregation is a count of the values in the area.
        gridsize : int or tuple, default 50
            Number of hexagonal bins along x- and y-axes. Defaults to uniform
            sampling along both axes when setting an integer but independent
            bin sampling can be specified a tuple of integers corresponding to
            the number of bins along each axis.
        logz : bool, default False
            Whether to apply log scaling to the z-axis.
        min_count : int, optional
            The display threshold before a bin is shown, by default bins with
            a count of less than 1 are hidden.
        **kwds : optional
            Additional keyword arguments are documented in :ref:`plot-options`.
            Run ``hvplot.help('hexbin')`` for the full method documentation.

        Returns
        -------
        :class:`holoviews:holoviews.element.HexTiles` or Panel object
            A HoloViews HexTiles element or Panel object if using Panel widgets.
            You can `print` the object to study its composition and run:

            .. code-block:: python

                import holoviews as hv
                hv.help(the_holoviews_object)

            to learn more about its parameters and options.

        See Also
        --------
        :meth:`heatmap` : Heatmap from tabular data.
        :meth:`scatter` : Scatter plot for 2D data points.

        References
        ----------
        - Bokeh: https://docs.bokeh.org/en/latest/docs/gallery/hexbin.html
        - HoloViews: https://holoviews.org/reference/elements/bokeh/HexTiles.html
        - Plotly: https://plotly.com/python/hexbin-mapbox/
        - Wiki: https://think.design/services/data-visualization-data-design/hexbin/

        Examples
        --------
        Basic hexbin plot

        .. code-block:: python

            import hvplot.pandas  # noqa
            import pandas as pd
            import numpy as np

            df = pd.DataFrame({
                "x": 2 + 2 * np.random.standard_normal(10000),
                "y": 2 + 2 * np.random.standard_normal(10000),
            })

            df.hvplot.hexbin(aspect=1)
        """
        return self(
            x,
            y,
            kind='hexbin',
            C=C,
            colorbar=colorbar,
            gridsize=gridsize,
            logz=logz,
            min_count=min_count,
            **kwds,
        )

    def bivariate(
        self, x=None, y=None, colorbar=True, bandwidth=None, cut=3, filled=False, levels=10, **kwds
    ):
        """
        A bivariate plot uses nested contours (or contours combined with color)
        to indicate regions of higher local density.

        Bivariate plots provide a convenient way to visualize a 2D distribution
        of values as a Kernel Density Estimate (KDE) and therefore provide a 2D
        extension to :py:meth:`~.kde`. KDE is a non-parametric way to estimate
        the probability density function of a random variable.

        The KDE works by placing a Gaussian kernel at each sample with the supplied
        bandwidth, which are then summed to produce the density estimate. By default
        the bandwidth is determined using the Scott's method, which usually produces
        good results, but it may be overridden by an explicit value.

        Bivariate plots can be a useful alternative to scatter plots, if the data
        are too dense to plot each point individually.

        Reference: https://hvplot.holoviz.org/ref/api/manual/hvplot.hvPlot.bivariate.html

        Plotting options: https://hvplot.holoviz.org/ref/plotting_options/index.html

        Parameters
        ----------
        x : str, optional
            Field name to draw x-positions from. If not specified, the index is used.
        y : str, optional
            Field name to draw y-positions from.
        colorbar : bool, default True
            Whether to display a colorbar.
        bandwidth : float, optional
            Allows supplying explicit bandwidth value of the kernel for the
            density estimate, rather than relying on Scott. Higher value
            yields smoother contours. Default is None.
        cut : float, default 3
            Draw the estimate to cut * bw from the extreme data points.
        filled : bool, default False
            If True the contours will be filled.
        levels : int or list, default 10
            The number of contour lines to draw or a list of scalar values used
            to specify the contour levels.
        **kwds : optional
            Additional keyword arguments are documented in :ref:`plot-options`.
            Run ``hvplot.help('bivariate')`` for the full method documentation.

        Returns
        -------
        :class:`holoviews:holoviews.element.Bivariate` or Panel object
            A HoloViews Bivariate element or Panel object if using Panel widgets.
            You can `print` the object to study its composition and run:

            .. code-block:: python

                import holoviews as hv
                hv.help(the_holoviews_object)

            to learn more about its parameters and options.

        References
        ----------
        - ggplot: https://bio304-class.github.io/bio304-fall2017/ggplot-bivariate.html
        - HoloViews: https://holoviews.org/reference/elements/bokeh/Bivariate.html
        - Plotly: https://plotly.com/python/2d-histogram-contour/
        - Matplotlib: https://matplotlib.org/stable/api/_as_gen/matplotlib.pyplot.contour.html
        - Seaborn: https://seaborn.pydata.org/generated/seaborn.kdeplot.html
        - Wiki: https://en.wikipedia.org/wiki/Kernel_density_estimation

        Notes
        -----
        This function requires ``scipy`` to be installed.

        Examples
        --------
        Basic bivariate plot

        .. code-block:: python

            import hvplot.pandas # noqa
            import numpy as np
            import pandas as pd

            x, y = np.random.multivariate_normal([0, 0], [[1, 0.8], [0.8, 1]], 1000).T
            df = pd.DataFrame({"x": x, "y": y})

            df.hvplot.bivariate(data_aspect=1)
        """
        return self(
            x,
            y,
            kind='bivariate',
            colorbar=colorbar,
            bandwidth=bandwidth,
            cut=cut,
            filled=filled,
            levels=levels,
            **kwds,
        )

    def bar(self, x=None, y=None, stacked=False, **kwds):
        """
        Create a vertical bar chart.

        A bar chart displays data using rectangular bars with heights
        proportional to the values they represent. It is ideal for comparing
        quantities across different categories and showing rankings or differences.

        Reference: https://hvplot.holoviz.org/ref/api/manual/hvplot.hvPlot.bar.html

        Plotting options: https://hvplot.holoviz.org/ref/plotting_options/index.html

        Parameters
        ----------
        x : str, optional
            Field name for x-axis positions. If not specified, the index is used.
        y : str or list of str, optional
            Field name(s) for bar heights. If not specified, all numerical
            fields are used.
        stacked : bool, default False
            Whether to stack multiple series on top of each other. When True,
            bars are stacked vertically; when False, bars are grouped side-by-side.
        color : str or list of str, optional
            Color specification for bars. Can be:

            - Field name containing numerical values or color strings
            - Single color string (name, RGB, or RGBA code), e.g., 'red' or '#a98d19'
            - Sequence of colors applied to each series, e.g., ['red', 'green', 'blue']
        **kwds : optional
            Additional keyword arguments documented in :ref:`plot-options`.
            Run ``hvplot.help('bar')`` for the full method documentation.

        Returns
        -------
        :class:`holoviews:holoviews.element.Bars` or Panel object
            A HoloViews Bars element or Panel object if using Panel widgets.
            You can ``print`` the object to study its composition and run:

            .. code-block:: python

                import holoviews as hv
                hv.help(the_holoviews_object)

            to learn more about its parameters and options.

        See Also
        --------
        :meth:`barh` : Horizontal bar plot.

        References
        ----------
        - Bokeh: https://docs.bokeh.org/en/latest/docs/reference/models/glyphs/vbar.html
        - HoloViews: https://holoviews.org/reference/elements/bokeh/Bars.html
        - Matplotlib: https://matplotlib.org/stable/api/_as_gen/matplotlib.pyplot.bar.html
        - Pandas: https://pandas.pydata.org/docs/reference/api/pandas.DataFrame.plot.bar.html
        - Plotly: https://plotly.com/python/bar-charts/
        - Wiki: https://en.wikipedia.org/wiki/Bar_chart

        Examples
        --------
        Simple vertical bar plot

        Bar plots are ideal for comparing quantities across different categories. Here's
        how to create a basic vertical bar chart.

        .. code-block:: python

            import hvplot.pandas  # noqa
            import pandas as pd

            df = pd.DataFrame({
                'Project' : ['hvPlot', 'HoloViews', 'Panel'],
                'Downloads': [519000, 852000, 1371000],
            })

            df.hvplot.bar(x='Project', y='Downloads', title='Project downloads', width=500)
        """
        return self(x, y, kind='bar', stacked=stacked, **kwds)

    def barh(self, x=None, y=None, stacked=False, **kwds):
        """
        Create a horizontal bar plot.

        A horizontal bar plot represents data with rectangular bars
        with heights proportional to the values that they represent. The y-axis of the chart
        plots categories and the x-axis represents the value scale.
        The bars are of equal width which allows for instant comparison of data.

        `barh` can be used on dataframes with regular Index or MultiIndex.

        Reference: https://hvplot.holoviz.org/ref/api/manual/hvplot.hvPlot.barh.html

        Plotting options: https://hvplot.holoviz.org/ref/plotting_options/index.html

        Parameters
        ----------
        x : str, optional
            Field name to draw values from. If not specified, the index is used.
        y : str, optional
            Field name to draw categories from. If not specified, all numerical
            columns are used.
        stacked : bool, default False
            If True, creates a stacked horizontal bar plot.
        **kwds : optional
            Additional keyword arguments are documented in :ref:`plot-options`.
            Run ``hvplot.help('barh')`` for the full method documentation.

        Returns
        -------
        :class:`holoviews:holoviews.element.Bars` or Panel object
            A HoloViews Bars element or Panel object if using Panel widgets.
            You can `print` the object to study its composition and run:

            .. code-block:: python

                import holoviews as hv
                hv.help(the_holoviews_object)

            to learn more about its parameters and options.

        See Also
        --------
        :meth:`bar` : Vertical bar plot.

        References
        ----------
        - Bokeh: https://docs.bokeh.org/en/latest/docs/reference/models/glyphs/hbar.html
        - HoloViews: https://holoviews.org/reference/elements/bokeh/Bars.html
        - Matplotlib: https://matplotlib.org/stable/gallery/lines_bars_and_markers/barh.html
        - Pandas: https://pandas.pydata.org/docs/reference/api/pandas.DataFrame.plot.barh.html
        - Plotly: https://plotly.com/python/horizontal-bar-charts/
        - Wiki: https://en.wikipedia.org/wiki/Bar_chart

        Examples
        --------
        Simple horizontal bar plot

        Bar plots are ideal for comparing quantities across different categories. Here's
        how to create a basic horizontal bar chart.

        .. code-block:: python

            import hvplot.pandas  # noqa
            import pandas as pd

            df = pd.DataFrame({
                'Project' : ['hvPlot', 'HoloViews', 'Panel'],
                'Downloads': [519000, 852000, 1371000],
            })

            df.hvplot.barh(x='Project', y='Downloads', title='Project downloads', width=500)
        """
        return self(x, y, kind='barh', stacked=stacked, **kwds)

    def box(self, y=None, by=None, **kwds):
        """
        Create a box plot showing data distribution.

        The box plot gives you a visual idea about the *locality*, *spread*, and *skewness* of
        numerical data through their quartiles. It is also known as a *box and whiskers plot*.

        Box plots are most useful when grouped by additional dimensions.

        Reference: https://hvplot.holoviz.org/ref/api/manual/hvplot.hvPlot.box.html

        Plotting options: https://hvplot.holoviz.org/ref/plotting_options/index.html

        Parameters
        ----------
        y : str or sequence, optional
            Field(s) in the *wide* data to compute distribution from. If none is provided all
            numerical fields will be used.
        by : str or sequence, optional
            Field in the *long* data to group by.
        **kwds : optional
            Additional keyword arguments are documented in :ref:`plot-options`.
            Run ``hvplot.help('box')`` for the full method documentation.

        Returns
        -------
        :class:`holoviews:holoviews.element.BoxWhisker` or Panel object
            A HoloViews BoxWhisker element or Panel object if using Panel widgets.
            You can `print` the object to study its composition and run:

            .. code-block:: python

                import holoviews as hv
                hv.help(the_holoviews_object)

            to learn more about its parameters and options.

        See Also
        --------
        :meth:`violin` : Violin plot showing data distribution.
        :meth:`hist` : Histogram plot.
        :meth:`kde` : Kernel Density Estimate plot.

        References
        ----------
        - Bokeh: https://docs.bokeh.org/en/latest/docs/examples/topics/stats/boxplot.html
        - HoloViews: https://holoviews.org/reference/elements/bokeh/BoxWhisker.html
        - Matplotlib: https://matplotlib.org/stable/plot_types/stats/boxplot_plot.html#sphx-glr-plot-types-stats-boxplot-plot-py
        - Pandas: https://pandas.pydata.org/docs/reference/api/pandas.DataFrame.boxplot.html
        - Plotly: https://plotly.com/python/box-plots/
        - Wiki: https://en.wikipedia.org/wiki/Box_plot

        Examples
        --------
        Basic box plot

        .. code-block:: python

            import hvplot.pandas  # noqa
            import numpy as np
            import pandas as pd

            df = pd.DataFrame(np.random.randn(25, 4), columns=list('ABCD'))

            df.hvplot.box()
        """
        return self(kind='box', x=None, y=y, by=by, **dict(kwds, hover=False))

    def violin(self, y=None, by=None, **kwds):
        """
        Create a violin plot showing data distribution.

        Violin plots are similar to box plots, but they provide a better sense of the
        distribution of data.

        Note that violin plots depend on the ``scipy`` library.

        Reference: https://hvplot.holoviz.org/ref/api/manual/hvplot.hvPlot.violin.html

        Plotting options: https://hvplot.holoviz.org/ref/plotting_options/index.html

        Parameters
        ----------
        y : str or sequence, optional
            Field(s) in the *wide* data to compute distribution from. If none is provided all
            numerical fields will be used.
        by : str or sequence, optional
            Field in the *long* data to group by.
        **kwds : optional
            Additional keyword arguments are documented in :ref:`plot-options`.
            Run ``hvplot.help('violin')`` for the full method documentation.

        Returns
        -------
        :class:`holoviews:holoviews.element.Violin` or Panel object
            A HoloViews Violin element or Panel object if using Panel widgets.
            You can `print` the object to study its composition and run:

            .. code-block:: python

                import holoviews as hv
                hv.help(the_holoviews_object)

            to learn more about its parameters and options.

        See Also
        --------
        :meth:`box` : Box plot showing data distribution.
        :meth:`hist` : Histogram plot.
        :meth:`kde` : Kernel Density Estimate plot.

        References
        ----------
        - Seaborn: https://seaborn.pydata.org/generated/seaborn.violinplot.html
        - HoloViews: https://holoviews.org/reference/elements/bokeh/Violin.html
        - Matplotlib: https://matplotlib.org/stable/api/_as_gen/matplotlib.axes.Axes.violinplot.html
        - Plotly: https://plotly.com/python/violin/
        - Wiki: https://en.wikipedia.org/wiki/Violin_plot

        Examples
        --------
        Basic violin plot

        .. code-block:: python

            import hvplot.pandas  # noqa
            import numpy as np
            import pandas as pd

            df = pd.DataFrame(np.random.randn(25, 3), columns=list('ABC'))

            df.hvplot.violin()
        """
        return self(kind='violin', x=None, y=y, by=by, **dict(kwds, hover=False))

    def hist(
        self, y=None, by=None, bins=20, bin_range=None, normed=False, cumulative=False, **kwds
    ):
        """
        Create a histogram that displays the distribution of continuous data.

        A histogram represents the frequency distribution of data by dividing it
        into bins and showing the count or density for each bin. It is fundamental
        for understanding the shape, central tendency, and spread of data distributions.

        Reference: https://hvplot.holoviz.org/ref/api/manual/hvplot.hvPlot.hist.html

        Plotting options: https://hvplot.holoviz.org/ref/plotting_options/index.html

        Parameters
        ----------
        y : str or list of str, optional
            Field name(s) to compute distribution from. Should contain continuous
            data, not categorical. If not specified, all numerical fields are used.
        by : str or list of str, optional
            Field name(s) to group data by before computing histograms.
        bins : int, str, array-like, default 20
            Bin specification. Can be:

            - int: Number of equal-width bins
            - str: Method for automatic bin selection ('auto', 'fd', 'scott', etc.)
            - array-like: Explicit bin edges or list or tuples

            See :func:`numpy.histogram_bin_edges` for more options for automatic bin selection.
        bin_range : tuple, optional
            Lower and upper range of bins as (min, max). If not specified,
            uses the data range.
        normed : bool or str, default False
            Normalization mode:

            - False: Raw frequency counts
            - True or 'integral': Density normalized so integral equals 1
            - 'height': Normalized so maximum bin height equals 1
        cumulative : bool, default False
            If True, compute cumulative histogram where each bin represents
            the count up to that bin.
        **kwds : optional
            Additional keyword arguments documented in :ref:`plot-options`.
            Run ``hvplot.help('hist')`` for the full method documentation.

        Returns
        -------
        :class:`holoviews:holoviews.element.Histogram` or Panel object
            A HoloViews Histogram element or Panel object if using Panel widgets.
            You can ``print`` the object to study its composition and run:

            .. code-block:: python

                import holoviews as hv
                hv.help(the_holoviews_object)

            to learn more about its parameters and options.

        See Also
        --------
        :meth:`kde` : Kernel Density Estimate plot.
        :meth:`bivariate` : 2D KDE plot.
        :meth:`contour` : Isolines plot for gridded data.

        References
        ----------
        - Bokeh: https://docs.bokeh.org/en/latest/docs/examples/topics/stats/histogram.html
        - HoloViews: https://holoviews.org/reference/elements/bokeh/Histogram.html
        - Pandas: https://pandas.pydata.org/pandas-docs/stable/reference/api/pandas.DataFrame.plot.hist.html
        - Plotly: https://plotly.com/python/histograms/
        - Matplotlib: https://matplotlib.org/stable/api/_as_gen/matplotlib.pyplot.hist.html
        - Seaborn: https://seaborn.pydata.org/generated/seaborn.histplot.html
        - Wiki: https://en.wikipedia.org/wiki/Histogram

        Examples
        --------
        Histograms are used to approximate the distribution of continuous data by
        dividing the range into bins and counting the number of observations in each
        bin.

        Basic histogram plot

        .. code-block:: python

            import hvplot.pandas  # noqa
            import numpy as np
            import pandas as pd

            df = pd.DataFrame({'values': np.random.normal(loc=0, scale=1, size=1000)})

            df.hvplot.hist()
        """
        return self(
            kind='hist',
            x=None,
            y=y,
            by=by,
            bins=bins,
            bin_range=bin_range,
            normed=normed,
            cumulative=cumulative,
            **kwds,
        )

    def kde(self, y=None, by=None, **kwds):
        """
        The Kernel density estimate (`kde`) plot shows the distribution of the data.

        The KDE works by placing a Gaussian kernel at each sample with the supplied
        bandwidth, which are then summed to produce the density estimate. By default
        the bandwidth is determined using the Scott's method, which usually produces
        good results, but it may be overridden by an explicit value.

        ``density`` is an alias of ``kde``.

        Reference: https://hvplot.holoviz.org/ref/api/manual/hvplot.hvPlot.kde.html

        Plotting options: https://hvplot.holoviz.org/ref/plotting_options/index.html

        Parameters
        ----------
        y : str or sequence, optional
            Field(s) in the data to compute distribution on. If not specified all numerical fields
            are used.
        by : str or sequence, optional
            Field(s) in the data to group by.
        bandwidth : float, optional
            Allows supplying explicit bandwidth value of the kernel for the
            density estimate, rather than relying on Scott. Higher value
            yields smoother contours. Default is None.
        cut : float, optional
            Draw the estimate to cut * bw from the extreme data points. Default is 3.
        filled : bool, optional
            Whether the bivariate contours should be filled. Default is True.
        bw_method : optional
            Not supported.
        ind : optional
            Not supported.
        **kwds : optional
            Additional keyword arguments are documented in :ref:`plot-options`.
            Run ``hvplot.help('kde')`` for the full method documentation.

        Returns
        -------
        :class:`holoviews:holoviews.element.Distribution` or Panel object
            A HoloViews Distribution element or Panel object if using Panel widgets.
            You can `print` the object to study its composition and run:

            .. code-block:: python

                import holoviews as hv
                hv.help(the_holoviews_object)

            to learn more about its parameters and options.

        See Also
        --------
        :meth:`hist` : Histogram plot.
        :meth:`bivariate` : 2D KDE plot.
        :meth:`contour` : Isolines plot for gridded data.

        References
        ----------
        - HoloViews: https://holoviews.org/reference/elements/bokeh/Distribution.html
        - Pandas: https://pandas.pydata.org/docs/reference/api/pandas.DataFrame.plot.kde.html
        - Plotly: https://plotly.com/python/distplot/
        - Seaborn: https://seaborn.pydata.org/generated/seaborn.kdeplot.html
        - Wiki: https://en.wikipedia.org/wiki/Kernel_density_estimation

        Notes
        -----
        This function requires ``scipy`` to be installed.

        Examples
        --------
        Basic KDE

        This example shows a KDE plot built from a sample of a Weibull distribution
        using ``kde`` with its default parameters.

        .. code-block:: python

            import hvplot.pandas
            import numpy as np
            import pandas as pd

            df = pd.DataFrame({'values': np.random.weibull(5, size=1000)})

            df.hvplot.kde()
        """
        return self(kind='kde', x=None, y=y, by=by, **kwds)

    def density(self, y=None, by=None, **kwds):
        """Alias of :meth:`hvplot.hvPlot.kde`."""
        return self(kind='kde', x=None, y=y, by=by, **kwds)

    def table(self, columns=None, **kwds):
        """
        Display data as a table.

        Reference: https://hvplot.holoviz.org/ref/api/manual/hvplot.hvPlot.table.html

        Plotting options: https://hvplot.holoviz.org/ref/plotting_options/index.html

        Parameters
        ----------
        columns : str or sequence, optional
            The field(s) to display as columns.
        **kwds : optional
            Additional keyword arguments are documented in :ref:`plot-options`.
            Run ``hvplot.help('table')`` for the full method documentation.

        Returns
        -------
        :class:`holoviews:holoviews.element.Table` or Panel object
            A HoloViews Table element or Panel object if using Panel widgets.
            You can `print` the object to study its composition and run:

            .. code-block:: python

                import holoviews as hv
                hv.help(the_holoviews_object)

            to learn more about its parameters and options.

        References
        ----------
        - HoloViews: https://holoviews.org/reference/elements/bokeh/Table.html
        - Plotly: https://plotly.com/python/table/
        - Matplotlib: https://matplotlib.org/stable/api/_as_gen/matplotlib.pyplot.table.html
        """
        return self(kind='table', **dict(kwds, columns=columns))

    def dataset(self, columns=None, **kwds):
        """
        Wrap data in a HoloViews Dataset object.

        Wraps the dataset in a :class:`holoviews:holoviews.element.Dataset`
        object for further processing with HoloViews.

        Parameters
        ----------
        columns : str or sequence, optional
            The field(s) to include in the dataset.
        **kwds : optional
            Additional keyword arguments are documented in :ref:`plot-options`.
            Run ``hvplot.help('dataset')`` for the full method documentation.

        Returns
        -------
        :class:`holoviews:holoviews.element.Dataset` or Panel object
            A HoloViews Dataset element or Panel object if using Panel widgets.
            You can `print` the object to study its composition and run:

            .. code-block:: python

                import holoviews as hv
                hv.help(the_holoviews_object)

            to learn more about its parameters and options.

        References
        ----------
        - HoloViews Tabular: https://holoviews.org/getting_started/Tabular_Datasets.html
        - HoloViews Gridded: https://holoviews.org/getting_started/Gridded_Datasets.html
        """
        return self(kind='dataset', **dict(kwds, columns=columns))

    def points(self, x=None, y=None, **kwds):
        """
        Create a points plot for 2D coordinate visualization.

        A points plot visualizes positions in a 2D space. This is useful for example for
        geographic plots.

        Although the :meth:`hvplot.hvPlot.scatter` plot is superficially
        similar to the ``points`` plot (they can generate plots that look
        identical), the two plot types are semantically quite different.
        The fundamental difference is that ``scatter`` is used to visualize
        data where the y variable is dependent, unlike ``points``.

        This difference means that ``points`` plots can most naturally
        overlay with other plots that express independent variables in
        two-dimensional space, such as raster types like
        :meth:`hvplot.hvPlot.image`. Conversely, ``scatter`` expresses a
        dependent relationship between x and y and thus most naturally
        overlay with chart types such as :meth:`hvplot.hvPlot.line`.

        Reference: https://hvplot.holoviz.org/ref/api/manual/hvplot.hvPlot.points.html

        Plotting options: https://hvplot.holoviz.org/ref/plotting_options/index.html

        Parameters
        ----------
        x : str, optional
            The coordinate variable along the x-axis. Default is the first numeric field.
        y : str, optional
            The coordinate variable along the y-axis. Default is the second numeric field.
        c : str, optional
            The dimension to color the points by.
        s : int, optional
            The size of the marker. Also available as 'size'.
        marker : str, optional
            The marker shape specified above can be any supported by matplotlib, e.g. s, d, o etc.
            See https://matplotlib.org/stable/api/markers_api.html.
        scale : float, optional
            Scaling factor to apply to point scaling. Default is 1.
        logz : bool, optional
            Whether to apply log scaling to the z-axis. Default is False.
        **kwds : optional
            Additional keyword arguments are documented in :ref:`plot-options`.
            Run ``hvplot.help('points')`` for the full method documentation.

        Returns
        -------
        :class:`holoviews:holoviews.element.Points` or Panel object
            A HoloViews Points element or Panel object if using Panel widgets.
            You can `print` the object to study its composition and run:

            .. code-block:: python

                import holoviews as hv
                hv.help(the_holoviews_object)

            to learn more about its parameters and options.

        See Also
        --------
        :meth:`scatter` : Scatter plot for 2D data points.

        References
        ----------
        - HoloViews: https://holoviews.org/reference/elements/bokeh/Points.html

        Examples
        --------
        Basic points plot

        This example shows how to create a simple points plot.

        .. code-block:: python

            import hvplot.pandas  # noqa
            import pandas as pd

            df = pd.DataFrame({"x": [0, 1, 2, 3], "y": [0, 1, 4, 9]})

            df.hvplot.points(x="x", y="y")
        """
        return self(x, y, kind='points', **kwds)

    def vectorfield(self, x=None, y=None, angle=None, mag=None, **kwds):
        """
        Create a vector field plot showing direction and magnitude at each point.

        A vector field plot (also known as a quiver plot) displays vectors at
        specified coordinates, each defined by a magnitude and angle. It is useful
        for visualizing flow fields, gradients, forces, or any directional data.

        Reference: https://hvplot.holoviz.org/ref/api/manual/hvplot.hvPlot.vectorfield.html

        Plotting options: https://hvplot.holoviz.org/ref/plotting_options/index.html

        Parameters
        ----------
        x : str,
            Field name for x-coordinates of vector origins.
        y : str,
            Field name for y-coordinates of vector origins.
        angle : str,
            Field name containing vector angles in radians. The angle is measured
            counterclockwise from the positive x-axis.
        mag : str,
            Field name containing vector magnitudes (lengths).
        **kwds : optional
            Additional keyword arguments documented in :ref:`plot-options`.
            Run ``hvplot.help('vectorfield')`` for the full method documentation.

        Returns
        -------
        :class:`holoviews:holoviews.element.VectorField` or Panel object
            A HoloViews VectorField element or Panel object if using Panel widgets.
            You can ``print`` the object to study its composition and run:

            .. code-block:: python

                import holoviews as hv
                hv.help(the_holoviews_object)

            to learn more about its parameters and options.

        References
        ----------
        - HoloViews: https://holoviews.org/reference/elements/bokeh/VectorField.html
        - Matplotlib: https://matplotlib.org/stable/api/_as_gen/matplotlib.pyplot.quiver.html
        - Plotly: https://plotly.com/python/quiver-plots/
        - Wiki: https://simple.wikipedia.org/wiki/Vector_field

        Examples
        --------
        Basic vectorfield plot

        In this example we create a simple DataFrame with 4 columns ``x``, ``y``,
        ``angle`` and ``mag``. ``x`` and ``y`` represent the pivot point of the
        vectors/arrows which is by default defined to be in the middle, demonstrated by
        overlaid points plot. ``angle`` defines the arrow direction expressed in radian.
        ``mag`` defines how long the arrows should be; the magnitudes are rescaled by
        default to the minimum distance between individual arrows.

        .. code-block:: python

            import hvplot.pandas
            import pandas as pd
            import numpy as np

            df = pd.DataFrame(dict(
                x=[-1, 0, 1, 0],
                y=[0, -1, 0, 1],
                angle=[0, np.pi/2, np.pi, 3*np.pi/2],
                mag=[2, 4, 6, 8],
            ))

            df.hvplot.points(x="x", y="y", frame_width=200) *\
            df.hvplot.vectorfield(
                x="x", y="y", angle="angle", mag="mag",
                data_aspect=1, padding=0.4, frame_width=200,
            ).opts(magnitude="mag")
        """
        return self(x, y, angle=angle, mag=mag, kind='vectorfield', **kwds)

    def polygons(self, x=None, y=None, c=None, **kwds):
        """
        Create a polygon plot for visualizing geometric shapes and regions.

        A polygon plot displays closed geometric shapes defined by their boundary
        coordinates. It is commonly used with geographic data (e.g., GeoPandas
        GeoDataFrames) to visualize administrative boundaries, regions, or any
        other area-based data.

        Reference: https://hvplot.holoviz.org/ref/api/manual/hvplot.hvPlot.polygons.html

        Plotting options: https://hvplot.holoviz.org/ref/plotting_options/index.html

        Parameters
        ----------
        x : str, optional
            Field name for x-coordinates. For GeoPandas data, this is typically
            handled automatically from geometry columns.
        y : str, optional
            Field name for y-coordinates. For GeoPandas data, this is typically
            handled automatically from geometry columns.
        c : str, optional
            Field name to color polygons by. Can be numerical (for continuous
            color mapping) or categorical (for discrete colors).
        logz : bool, default False
            Whether to apply logarithmic scaling to the color mapping.
        **kwds : optional
            Additional keyword arguments documented in :ref:`plot-options`.
            Run ``hvplot.help('polygons')`` for the full method documentation.

        Returns
        -------
        :class:`holoviews:holoviews.element.Polygons` or Panel object
            A HoloViews Polygons element or Panel object if using Panel widgets.
            You can ``print`` the object to study its composition and run:

            .. code-block:: python

                import holoviews as hv
                hv.help(the_holoviews_object)

            to learn more about its parameters and options.

        Examples
        --------
        Basic polygons plot

        In this example we display a very simple ``polygons`` plot, from a GeoPandas
        ``GeoDataFrame`` built from Shapely ``Polygon``s.

        .. code-block:: python

            import geopandas as gpd
            import hvplot.pandas  # noqa
            from shapely.geometry import Polygon

            poly1 = Polygon([(0, 0), (1, 0), (1, 1), (0, 1)])
            poly2 = Polygon([(1, 1), (2, 1), (2, 2), (1, 2)])
            poly3 = Polygon([(2, 2), (3, 2), (3, 3), (2, 3)])

            gdf = gpd.GeoDataFrame({'geometry': [poly1, poly2, poly3]})

            gdf.hvplot.polygons()
        """
        return self(x, y, c=c, kind='polygons', **kwds)

    def paths(self, x=None, y=None, c=None, **kwds):
        """
        Create a paths plot from line collections.

        Each path is a collection of independent x and y coordinates,
        represented from:

        - tabular data: 1 path
        - gridded data: 1 path
        - GeoPandas GeoDataFrame: as many paths as LineString/MultiLineString
          as geometries contained in the dataset

        Options like ``color`` or ``line_width`` are vectorized, i.e. each
        sub-line of a path can be displayed separately based on another dimension.
        For example, each sub-line of a hurricane path can be plotted with
        a color based on the wind speed.

        Parameters
        ----------
        x : str, optional
            Field name to draw x-coordinates from. If not specified, the index is used.
        y : str, optional
            Field name to draw y-coordinates from.
        c : str, optional
            Field to color the paths by.
        **kwds : optional
            Additional keyword arguments are documented in :ref:`plot-options`.
            Run ``hvplot.help('paths')`` for the full method documentation.

        Returns
        -------
        :class:`holoviews:holoviews.element.Path` or Panel object
            A HoloViews Path element or Panel object if using Panel widgets.
            You can `print` the object to study its composition and run:

            .. code-block:: python

                import holoviews as hv
                hv.help(the_holoviews_object)

            to learn more about its parameters and options.

        References
        ----------
        - HoloViews: https://holoviews.org/reference/elements/bokeh/Path.html

        Examples
        --------
        Basic paths plot from a DataFrame

        A simple set of x/y coordinates is needed to generate a ``paths`` plot. While
        looking similarly to the output of a ``line`` plot, the object returned is a
        HoloViews Path Element whose key dimensions are ``'x'`` and ``'y'``, while for a
        ``line`` plot the returned object is a Curve Element with ``'x'`` as key
        dimension and ``'y'`` as value dimension. This models the independence between x
        and y, which is for example appropriate for representing a trajectory like a
        hurricane track.

        .. code-block:: python

            import hvplot.pandas  # noqa
            import pandas as pd

            df = pd.DataFrame({'x': [0, 1, 2, 3], 'y': [0, 0.75, 1.25, 1.5]})

            df.hvplot.paths(x='x', y='y', aspect='equal')
        """
        return self(x, y, c=c, kind='paths', **kwds)

    def labels(self, x=None, y=None, text=None, **kwds):
        """
        Create a labels plot for text annotations.

        Labels are mostly useful when overlaid on top of other plots using the ``*``
        operator.

        Reference: https://hvplot.holoviz.org/ref/api/manual/hvplot.hvPlot.labels.html

        Plotting options: https://hvplot.holoviz.org/ref/plotting_options/index.html

        Parameters
        ----------
        x : str, optional
            The coordinate variable along the x-axis.
        y : str, optional
            The coordinate variable along the y-axis.
        text : str, optional
            The column to draw the text labels from; it's also possible to
            provide a template string containing the column names to
            automatically format the text, e.g. "{col1}, {col2}".
        **kwds : optional
            Additional keyword arguments are documented in :ref:`plot-options`.
            Run ``hvplot.help('labels')`` for the full method documentation.

        Returns
        -------
        :class:`holoviews:holoviews.element.Labels` or Panel object
            A HoloViews Labels element or Panel object if using Panel widgets.
            You can `print` the object to study its composition and run:

            .. code-block:: python

                import holoviews as hv
                hv.help(the_holoviews_object)

            to learn more about its parameters and options.

        References
        ----------
        - Bokeh: https://docs.bokeh.org/en/latest/docs/reference/models/glyphs/text.html
        - HoloViews: https://holoviews.org/reference/elements/bokeh/Labels.html
        - Matplotlib: https://matplotlib.org/stable/api/_as_gen/matplotlib.pyplot.text.html#matplotlib.pyplot.text
        - Plotly: https://plotly.com/python/text-and-annotations/

        Examples
        --------
        Basic points plot with labels

        This example shows how to overlay textual labels (e.g., a city name) on a 2D
        scatter plot. In order to avoid the labels being overlaid with the markers, the
        styling option ``text_baseline`` is set to ``'bottom'``, declaring that each
        label should be displayed above the point location.

        .. code-block:: python

            import hvplot.pandas
            import pandas as pd

            df = pd.DataFrame({
                'city': ['Buenos Aires', 'Brasilia', 'Santiago', 'Bogota', 'Caracas'],
                'country': ['Argentina', 'Brazil', 'Chile', 'Colombia', 'Venezuela'],
                'lat': [-34.58, -15.78, -33.45, 4.60, 10.48],
                'lon': [-58.66, -47.91, -70.66, -74.08, -66.86],
            })

            df.hvplot.points(x='lon', y='lat') * \
            df.hvplot.labels(
                x='lon', y='lat', text='city', text_baseline='bottom', hover=False, padding=0.2,
            )
        """
        return self(x, y, text=text, kind='labels', **kwds)


class hvPlotTabularDuckDB(hvPlotTabular):
    """hvPlot accessor for DuckDB relations and connections."""

    def _get_converter(self, x=None, y=None, kind=None, **kwds):
        import duckdb

        if Version(duckdb.__version__).release < (1, 4, 1):
            from duckdb.typing import (
                BIGINT,
                DOUBLE,
                FLOAT,
                HUGEINT,
                INTEGER,
                SMALLINT,
                TINYINT,
                UBIGINT,
                UINTEGER,
                USMALLINT,
                UTINYINT,
            )
        else:
            from duckdb.sqltypes import (
                BIGINT,
                DOUBLE,
                FLOAT,
                HUGEINT,
                INTEGER,
                SMALLINT,
                TINYINT,
                UBIGINT,
                UINTEGER,
                USMALLINT,
                UTINYINT,
            )

        params = dict(self._metadata, **kwds)
        x = x or params.pop('x', None)
        y = y or params.pop('y', None)
        kind = kind or params.pop('kind', None)

        # Handle DuckDB Relation and Connection objects
        if isinstance(self._data, (duckdb.DuckDBPyConnection, duckdb.DuckDBPyRelation)):
            if isinstance(self._data, duckdb.DuckDBPyConnection):
                data = self._data.df()
            else:
                data = self._data

            if params.get('hover_cols') != 'all':
                data_columns = data.columns
                possible_columns = [
                    [v] if isinstance(v, str) else v
                    for v in params.values()
                    if isinstance(v, (str, list))
                ]

                columns = (set(data_columns) & set(itertools.chain(*possible_columns))) or {
                    data_columns[0]
                }
                if y is None:
                    # When y is not specified HoloViewsConverter finds all the numeric
                    # columns and use them as y values (see _process_chart_y). We need
                    # to include these columns too.

                    if isinstance(data, duckdb.DuckDBPyRelation):
                        numeric_columns = data.select_types(
                            [
                                BIGINT,
                                FLOAT,
                                DOUBLE,
                                INTEGER,
                                SMALLINT,
                                TINYINT,
                                UBIGINT,
                                UINTEGER,
                                USMALLINT,
                                UTINYINT,
                                HUGEINT,
                            ]
                        ).columns
                    else:
                        numeric_columns = data.select_dtypes(include='number').columns
                    columns |= set(numeric_columns)
                xs = x if is_list_like(x) else (x,)
                ys = y if is_list_like(y) else (y,)
                columns |= {*xs, *ys}
                columns.discard(None)

            if isinstance(data, duckdb.DuckDBPyRelation):
                columns = sorted(columns, key=lambda c: data_columns.index(c))
                data = data.select(*columns).to_df()
            else:
                columns = sorted(columns, key=lambda c: data.columns.get_loc(c))
                data = data[list(columns)]
        else:
            raise ValueError(
                'Only duckdb.DuckDBPyConnection and duckdb.DuckDBPyRelation are supported'
            )

        return HoloViewsConverter(data, x, y, kind=kind, **params)


class hvPlotTabularPolars(hvPlotTabular):
    """hvPlot accessor for polars DataFrame, LazyFrame and Series."""

    @staticmethod
    def _get_polars_column_names(data) -> list[str]:
        try:
            return data.collect_schema().names()
        except AttributeError:  # `collect_schema` was added in 1.0
            return list(data.columns)

    def _get_converter(self, x=None, y=None, kind=None, **kwds):
        import polars as pl

        params = dict(self._metadata, **kwds)
        x = x or params.pop('x', None)
        y = y or params.pop('y', None)
        kind = kind or params.pop('kind', None)

        # Find columns which should be converted for LazyDataFrame and DataFrame
        if isinstance(self._data, (pl.LazyFrame, pl.DataFrame)):
            column_names = self._get_polars_column_names(self._data)

            if params.get('hover_cols') == 'all':
                columns = column_names
            else:
                possible_columns = [
                    [v] if isinstance(v, str) else v
                    for v in params.values()
                    if isinstance(v, (str, list))
                ]

                columns = set(column_names) & set(itertools.chain(*possible_columns))
                columns = columns or {column_names[0]}
                if y is None:
                    # When y is not specified HoloViewsConverter finds all the numeric
                    # columns and use them as y values (see _process_chart_y). We need
                    # to include these columns too.
                    if Version(pl.__version__).release >= (1, 0, 0):
                        num_dtypes = pl.selectors.numeric()
                    else:
                        num_dtypes = pl.col(pl.NUMERIC_DTYPES)
                    columns |= set(self._get_polars_column_names(self._data.select(num_dtypes)))
                xs = x if is_list_like(x) else (x,)
                ys = y if is_list_like(y) else (y,)
                columns |= {*xs, *ys}
                columns.discard(None)
                # Reorder the columns as in the data.
                columns = sorted(columns, key=lambda c: column_names.index(c))

        if isinstance(self._data, pl.DataFrame):
            data = self._data.select(columns).to_pandas()
        elif isinstance(self._data, pl.Series):
            data = self._data.to_pandas()
        elif isinstance(self._data, pl.LazyFrame):
            data = self._data.select(columns).collect().to_pandas()
        else:
            raise ValueError('Only Polars DataFrame, Series, and LazyFrame are supported')

        return HoloViewsConverter(data, x, y, kind=kind, **params)


class hvPlot(hvPlotTabular):
    """
    The plotting method: `df.hvplot(...)` creates a plot similarly to the familiar Pandas
    `df.plot` method.

    For more detailed options use a specific plotting method, e.g. `df.hvplot.line`.

    Reference: https://hvplot.holoviz.org/ref/api/index.html

    Plotting options: https://hvplot.holoviz.org/ref/plotting_options/index.html

    Parameters
    ----------
    x : str, optional
        Field name(s) to draw x-positions from. If not specified, the index is
        used.
    y : str or list, optional
        Field name(s) to draw y-positions from. If not specified, all numerical
        fields are used.
    kind : str, optional
        The kind of plot to generate, e.g. 'area', 'bar', 'line', 'scatter' etc. To see the
        available plots run `print(df.hvplot.__all__)`.
    **kwds : optional
        Additional keywords arguments are documented in :ref:`plot-options`.

    Returns
    -------
    A Holoviews object. You can `print` the object to study its composition and run `hv.help` on
    the object to learn more about its parameters and options.

    Examples
    --------

    .. code-block:: python

        import hvplot.pandas
        import pandas as pd

        df = pd.DataFrame(
            {
                "actual": [100, 150, 125, 140, 145, 135, 123],
                "forecast": [90, 160, 125, 150, 141, 141, 120],
                "numerical": [1.1, 1.9, 3.2, 3.8, 4.3, 5.0, 5.5],
                "date": pd.date_range("2022-01-03", "2022-01-09"),
                "string": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
            },
        )
        line = df.hvplot.line(
            x="numerical",
            y=["actual", "forecast"],
            ylabel="value",
            legend="bottom",
            height=500,
            color=["steelblue", "teal"],
            alpha=0.7,
            line_width=5,
        )
        line

    You can can add *markers* to a `line` plot by overlaying with a `scatter` plot.

    .. code-block:: python

        markers = df.hvplot.scatter(
            x="numerical", y=["actual", "forecast"], color=["#f16a6f", "#1e85f7"], size=50
        )
        line * markers

    Please note that you can pass widgets or reactive functions as arguments instead of
    literal values, c.f. https://hvplot.holoviz.org/user_guide/Widgets.html.
    """

    __all__ = [
        'line',
        'step',
        'scatter',
        'area',
        'errorbars',
        'heatmap',
        'hexbin',
        'bivariate',
        'bar',
        'barh',
        'box',
        'violin',
        'hist',
        'kde',
        'density',
        'table',
        'dataset',
        'points',
        'vectorfield',
        'polygons',
        'paths',
        'labels',
        'image',
        'rgb',
        'quadmesh',
        'contour',
        'contourf',
        'explorer',
    ]

    def image(self, x=None, y=None, z=None, colorbar=True, **kwds):
        """
        Create an image plot from gridded data.

        You can use image plots to display for example geographic data with independent latitude
        and longitude fields and a third dependent field.

        Reference: https://hvplot.holoviz.org/ref/api/manual/hvplot.hvPlot.image.html

        Plotting options: https://hvplot.holoviz.org/ref/plotting_options/index.html

        Parameters
        ----------
        x : str, optional
            The coordinate variable along the x-axis
        y : str, optional
            The coordinate variable along the y-axis
        z : str, optional
            The data variable to plot
        colorbar : bool, default True
            Whether to display a colorbar
        **kwds : optional
            Additional keywords arguments are documented in :ref:`plot-options`.
            Run ``hvplot.help('image')`` for the full method documentation.

        Returns
        -------
        :class:`holoviews:holoviews.element.Image` or Panel object
            You can `print` the object to study its composition and run:

            .. code-block:: python

                import holoviews as hv
                hv.help(the_holoviews_object)

            to learn more about its parameters and options.

        See Also
        --------
        :meth:`quadmesh` : Quadrilateral mesh plot.
        :meth:`rgb` : RGB image plot from multi-band data.

        References
        ----------
        - Bokeh: https://docs.bokeh.org/en/latest/docs/examples/topics/images/image.html
        - HoloViews: https://holoviews.org/reference/elements/bokeh/Image.html
        - Matplotlib: https://matplotlib.org/stable/tutorials/introductory/images.html
        - Plotly: https://plotly.com/python/imshow/

        Examples
        --------
        Basic image plot

        ``colorbar`` is True by default.

        .. code-block:: python

            import hvplot.xarray  # noqa
            import numpy as np
            import xarray as xr

            x = np.linspace(0, 10, 100)
            y = np.linspace(0, 5, 50)
            X, Y = np.meshgrid(x, y)
            data = np.exp(np.sin(X) * np.cos(Y) * 3)
            ds = xr.Dataset({"value": (["y", "x"], data)}, coords={"y": y, "x": x})

            ds.hvplot.image()
        """
        return self(x, y, z=z, kind='image', colorbar=colorbar, **kwds)

    def rgb(self, x=None, y=None, z=None, bands=None, **kwds):
        """
        Create an RGB image plot from multi-band data.

        RGB plots can be used to display images that are distributed as three separate "channels"
        or "bands".

        Reference: https://hvplot.holoviz.org/ref/api/manual/hvplot.hvPlot.rgb.html

        Plotting options: https://hvplot.holoviz.org/ref/plotting_options/index.html

        Parameters
        ----------
        x : str, optional
            The coordinate variable along the x-axis. By default the third
            coordinate of the dataset.
        y : str, optional
            The coordinate variable along the y-axis. By default the second
            coordinate of the dataset.
        bands : str, optional
            The coordinate variable to draw the RGB channels from. By default
            the first coordinate of the dataset.
        z : str, optional
            The data variable to plot
        **kwds : optional
            Additional keywords arguments are documented in :ref:`plot-options`.
            Run ``hvplot.help('rgb')`` for the full method documentation.

        Returns
        -------
        :class:`holoviews:holoviews.element.RGB` or Panel object
            You can `print` the object to study its composition and run:

            .. code-block:: python

                import holoviews as hv
                hv.help(the_holoviews_object)

            to learn more about its parameters and options.

        See Also
        --------
        image : Image plot from gridded data.

        References
        ----------
        - Bokeh: https://docs.bokeh.org/en/latest/docs/reference/models/glyphs/image_rgba.html
        - HoloViews: https://holoviews.org/reference/elements/bokeh/RGB.html
        - Matplotlib: https://matplotlib.org/stable/tutorials/introductory/images.html
        - Plotly: https://plotly.com/python/imshow/

        Examples
        --------
        Basic RGB plot

        This example demonstrates how to create a simple RGB image using synthetic data.
        Three 2D arrays representing the red, green, and blue color channels are stacked
        into a 3D ``xarray.DataArray`` and visualized using the ``rgb`` method. This
        ``DataArray`` is tailored to the default configuration of the ``rgb`` method:
        ``band`` as the first coordinate, ``y`` the second, and ``x`` the third. Set
        these keywords appropriately if your data is not structured this way.

        .. code-block:: python

            import numpy as np
            import xarray as xr
            import hvplot.xarray

            colors = np.array([
                [255,   0,   0],   # Red
                [  0, 255,   0],   # Green
                [  0,   0, 255],   # Blue
            ], dtype=np.uint8)
            rgb_array = np.repeat(colors[:, np.newaxis, :], 2, axis=1)
            rgb_array = np.transpose(rgb_array, (2, 0, 1))
            da = xr.DataArray(
                rgb_array,
                dims=("band", "y", "x"),
                coords={"band": ["R", "G", "B"], "y": np.arange(3), "x": np.arange(2)},
            )
            print(da.coords)

            da.hvplot.rgb(aspect=1)
        """
        if bands is not None:
            kwds['bands'] = bands
        return self(x, y, z=z, kind='rgb', **kwds)

    def quadmesh(self, x=None, y=None, z=None, colorbar=True, **kwds):
        """
        Create a quadrilateral mesh plot.

        QuadMesh allows you to plot values on an irregular grid by representing each value as a
        polygon. It is often useful for displaying projected geographic datasets.
        Note that this method can be slower than ``image``. To reduce the render
        time or the size of the saved plot, set ``rasterize=True`` to aggregate
        the values to the pixel. When rasterizing geographic plots, it is recommended
        to set ``project=True``.

        Reference: https://hvplot.holoviz.org/ref/api/manual/hvplot.hvPlot.quadmesh.html

        Plotting options: https://hvplot.holoviz.org/ref/plotting_options/index.html

        Parameters
        ----------
        x : str, optional
            The coordinate variable along the x-axis
        y : str, optional
            The coordinate variable along the y-axis
        z : str, optional
            The data variable to plot
        colorbar : bool, default True
            Whether to display a colorbar
        **kwds : optional
            Additional keywords arguments are documented in :ref:`plot-options`.
            Run ``hvplot.help('quadmesh')`` for the full method documentation.

        Returns
        -------
        :class:`holoviews:holoviews.element.QuadMesh` or Panel object
            You can `print` the object to study its composition and run:

            .. code-block:: python

                import holoviews as hv
                hv.help(the_holoviews_object)

            to learn more about its parameters and options.

        See Also
        --------
        :meth:`image` : Image plot from gridded data.

        References
        ----------
        - HoloViews: https://holoviews.org/reference/elements/bokeh/QuadMesh.html

        Examples
        --------
        Basic quadmesh plot

        We generate a dummy dataset with an irregular grid. ``colorbar`` is True by
        default.

        .. code-block:: python

            import hvplot.xarray  # noqa
            import numpy as np
            import xarray as xr

            np.random.seed(42)
            # Irregular grid
            x = np.sort(np.random.uniform(0, 10, size=40))
            y = np.sort(np.random.uniform(0, 5, size=30))
            X, Y = np.meshgrid(x, y)
            data = np.sin(X) * np.cos(Y) * 3
            ds = xr.Dataset({"value": (["y", "x"], data)}, coords={"y": y, "x": x})

            ds.hvplot.quadmesh(x='x', y='y', cmap='viridis')
        """
        return self(x, y, z=z, kind='quadmesh', colorbar=colorbar, **kwds)

    def contour(self, x=None, y=None, z=None, colorbar=True, levels=5, logz=False, **kwds):
        """
        Create a line contour plot.

        A contour plot displays isolines representing constant values in a 2D
        scalar field over gridded data.

        Reference: https://hvplot.holoviz.org/ref/api/manual/hvplot.hvPlot.contour.html

        Plotting options: https://hvplot.holoviz.org/ref/plotting_options/index.html

        Parameters
        ----------
        x : str, optional
            The coordinate variable along the x-axis
        y : str, optional
            The coordinate variable along the y-axis
        z : str, optional
            The data variable to plot
        colorbar : bool, default True
            Whether to display a colorbar.
        levels : int or list, default 5
            The number of contour lines to draw or a list of scalar values used
            to specify the contour levels.
        logz : bool, default False
            Whether to apply log scaling to the z-axis.
        **kwds : optional
            Additional keywords arguments are documented in :ref:`plot-options`.
            Run ``hvplot.help('contour')`` for the full method documentation.

        Returns
        -------
        :class:`holoviews:holoviews.element.Contours` or Panel object
            You can `print` the object to study its composition and run:

            .. code-block:: python

                import holoviews as hv
                hv.help(the_holoviews_object)

            to learn more about its parameters and options.

        See Also
        --------
        :meth:`contourf` : Filled contour plot.

        References
        ----------
        - HoloViews: https://holoviews.org/reference/elements/bokeh/Contours.html
        - Matplotlib: https://matplotlib.org/stable/api/_as_gen/matplotlib.pyplot.contour.html
        - Plotly: https://plotly.com/python/contour-plots/

        Examples
        --------
        Basic contour lines

        .. code-block:: python

            import hvplot.xarray  # noqa
            import numpy as np
            import xarray as xr

            x = y = np.linspace(-10, 10, 200)
            X, Y = np.meshgrid(x, y)
            Z = 10 * np.exp(-(X**2 + Y**2) / 20)
            ds = xr.DataArray(Z, coords=[("y", y), ("x", x)], name="z").to_dataset()

            ds.hvplot.contour(x="x", y="y", z="z", levels=10, cmap="viridis")
        """
        return self(x, y, z=z, kind='contour', colorbar=colorbar, levels=levels, logz=logz, **kwds)

    def contourf(self, x=None, y=None, z=None, colorbar=True, levels=5, logz=False, **kwds):
        """
        Create a filled contour plot for gridded data visualization.

        A filled contour plot displays smooth color-filled regions representing
        different value ranges in 2D scalar fields. It is useful for visualizing
        continuous data distributions, topographic maps, or any gridded data
        where you want to show smooth transitions between values.

        Reference: https://hvplot.holoviz.org/reference/xarray/contourf.html

        Plotting options: https://hvplot.holoviz.org/ref/plotting_options/index.html

        Parameters
        ----------
        x : str, optional
            Field name for the x-axis coordinate variable.
        y : str, optional
            Field name for the y-axis coordinate variable.
        z : str, optional
            Field name for the data variable to plot as filled contours.
        colorbar : bool, default True
            Whether to display a colorbar showing the value-to-color mapping.
        levels : int or list, default 5
            Number of contour levels to draw, or explicit list of scalar values
            defining the contour boundaries.
        logz : bool, default False
            Whether to apply logarithmic scaling to the z-axis values.
        **kwds : optional
            Additional keyword arguments documented in :ref:`plot-options`.
            Run ``hvplot.help('contourf')`` for the full method documentation.

        See Also
        --------
        :meth:`contour` : Line contour plot.

        Returns
        -------
        :class:`holoviews:holoviews.element.Contours` or Panel object
            A HoloViews Contours element or Panel object if using Panel widgets.
            You can ``print`` the object to study its composition and run:

            .. code-block:: python

                import holoviews as hv
                hv.help(the_holoviews_object)

            to learn more about its parameters and options.

        References
        ----------
        - HoloViews: https://holoviews.org/reference/elements/bokeh/Contours.html
        - Matplotlib: https://matplotlib.org/stable/api/_as_gen/matplotlib.pyplot.contour.html
        - Plotly: https://plotly.com/python/contour-plots/

        Examples
        --------
        Basic filled contours

        ``contourf`` fills the regions between contour lines with color, great for
        heatmap-like interpretation.

        .. code-block:: python

            import hvplot.xarray  # noqa
            import numpy as np
            import xarray as xr

            x = y = np.linspace(-10, 10, 200)
            X, Y = np.meshgrid(x, y)
            Z = 10 * np.exp(-(X**2 + Y**2) / 20)
            ds = xr.DataArray(Z, coords=[("y", y), ("x", x)], name="z").to_dataset()

            ds.hvplot.contourf(x="x", y="y", z="z", levels=10, cmap="viridis")
        """
        return self(
            x, y, z=z, kind='contourf', colorbar=colorbar, levels=levels, logz=logz, **kwds
        )


class hvPlotXugrid(hvPlot):
    """hvPlot interface for xugrid UgridDataArray and UgridDataset objects."""

    __all__ = [*hvPlot.__all__, 'trimesh']

    def _get_converter(self, x=None, y=None, kind=None, **kwds):
        import numpy as np
        import xarray as xr
        import xugrid as xu

        data = self._data
        kind = kind or kwds.pop('kind', None) or 'trimesh'

        if isinstance(data, xu.UgridDataset):
            z = kwds.get('z') or next(iter(data.data_vars))
            data = data[z]

        grid = data.grid

        if kind != 'trimesh':
            raise NotImplementedError(
                f"kind='{kind}' is not yet supported for xugrid data. "
                'Use .hvplot.trimesh() or convert to xarray/pandas first.'
            )

        face_dim = grid.face_dimension
        node_dim = grid.node_dimension

        # Unspecified extra dims become groupby sliders.
        extra_dims = [dim for dim in list(data.dims) if dim not in (face_dim, node_dim)]

        # If face data, defer the to_node() conversion to the trimesh()
        # method so it runs on already-sliced data (single time/level)
        # instead of the full multi-dimensional array.
        is_face_data = face_dim in data.dims
        if is_face_data:
            kwds['_xugrid_grid'] = grid

        connectivity = grid.face_node_connectivity
        if connectivity.shape[1] == 3:
            tris = np.asarray(connectivity)
        else:
            (_, _, tris), _ = grid.triangulation

        kwds['_xugrid_tris'] = tris
        kwds['_xugrid_node_x'] = np.asarray(grid.node_x)
        kwds['_xugrid_node_y'] = np.asarray(grid.node_y)

        if extra_dims:
            groupby = kwds.get('groupby', [])
            if isinstance(groupby, str):
                groupby = [groupby]
            else:
                groupby = list(groupby)
            for dim in extra_dims:
                if dim not in groupby:
                    groupby.append(dim)
            kwds['groupby'] = groupby

        # Only include proper 1D dimension coordinates (where the coord's
        # single dimension matches its name). 2D coords like FVCOM's
        # siglay(siglay, node) break the groupby machinery.
        coords = {}
        for k in data.coords:
            coord = data.coords[k]
            if hasattr(coord, 'dims') and len(coord.dims) == 1 and coord.dims[0] == k:
                coords[k] = coord
        # Ensure all extra dims have coordinates so groupby widgets work.
        # The xarray backend doesn't handle this case (see holoviz/hvplot#603).
        for dim in extra_dims:
            if dim not in coords:
                coords[dim] = np.arange(data.sizes[dim])
        name = data.name or 'z'
        xr_da = xr.DataArray(
            data.data,  # keeps dask arrays lazy
            dims=data.dims,
            coords=coords,
            name=name,
        )
        xr_ds = xr.Dataset({name: xr_da})
        kwds['z'] = name

        params = dict(self._metadata, **kwds)
        x = x or params.pop('x', None)
        y = y or params.pop('y', None)
        return HoloViewsConverter(xr_ds, x, y, kind=kind, **params)

    def trimesh(self, x=None, y=None, z=None, colorbar=True, filled=False, **kwds):
        """
        TriMesh plot for unstructured grid data.

        Creates a triangular mesh plot from xugrid UgridDataArray or
        UgridDataset objects. Supports rasterization for large meshes.

        .. versionadded:: 0.13.0

            Experimental support for xugrid.

        Parameters
        ----------
        x : string, optional
            The coordinate variable along the x-axis
        y : string, optional
            The coordinate variable along the y-axis
        z : string, optional
            The data variable to plot
        colorbar : boolean
            Whether to display a colorbar
        filled : boolean, default False
            Whether the triangles should be drawn as filled
        **kwds : optional
            Additional keywords arguments are documented in :ref:`plot-options`.

        Returns
        -------
        :class:`holoviews:holoviews.element.TriMesh` / Panel object
        """
        return self(x, y, z=z, kind='trimesh', colorbar=colorbar, filled=filled, **kwds)
