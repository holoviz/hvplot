"""Experimental support for Fugue (deprecated)."""

import warnings
from typing import Any

import panel as _pn

from . import _module_extensions, hvPlotTabular, post_patch
from .util import _find_stack_level, _fugue_ipython


def patch(name='hvplot', extension='bokeh', logo=False):
    """Register the hvPlot output extension with the fugue SQL API."""
    try:
        from fugue import DataFrames, Outputter
        from fugue.extensions import namespace_candidate, parse_outputter
    except ImportError as e:
        raise ImportError(
            'Could not add fugue support as it could not be imported. '
            'Please make sure you have installed fugue in your environment.'
        ) from e

    warnings.warn(
        'hvplot.fugue is deprecated and will be removed in a future version. '
        'If you rely on this integration, please let us know at '
        'https://github.com/holoviz/hvplot/issues/1705.',
        FutureWarning,
        stacklevel=_find_stack_level(),
    )

    import hvplot.pandas  # noqa: F401

    class _Visualize(Outputter):
        def __init__(self, func: str) -> None:
            super().__init__()
            self._func = func
            getattr(hvPlotTabular, func)  # ensure the func exists

        def process(self, dfs: DataFrames) -> None:
            """
            Process the dataframes and output the result as
            a pn.Column.

            Parameters
            ----------
            dfs: fugue.DataFrames
            """
            charts = []
            for df in dfs.values():
                params = dict(self.params)
                opts: dict[str, Any] = params.pop('opts', {})
                chart = getattr(df.as_pandas().hvplot, self._func)(**params).opts(**opts)
                charts.append(chart)
            col = _pn.Column(*charts)
            try:
                if not _fugue_ipython:
                    get_ipython()
            except NameError:
                col.show()  # in script
            else:
                from IPython.display import display

                display(col)  # in notebook

    if 'hvplot.fugue' not in _module_extensions:

        @parse_outputter.candidate(namespace_candidate(name, lambda x: isinstance(x, str)))
        def _parse_hvplot(obj: tuple[str, str]) -> Outputter:
            return _Visualize(obj[1])

        _module_extensions.add('hvplot.fugue')

    post_patch(extension, logo)


patch()
