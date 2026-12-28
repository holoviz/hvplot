import numpy as np
import pandas as pd
import pytest
from holoviews import Store
from holoviews.element import HeatMap
from holoviews.testing import assert_element_equal

from hvplot.tests._deps import pandas_and_dask


@pytest.fixture(scope='module')
def df():
    return pd.DataFrame({'x': [1, 1, 2], 'y': ['A', 'B', 'B'], 'value': [1.0, 3.0, 5.0]})


def test_x(df, hvplot_pandas):
    plot = df.hvplot.heatmap(x='y', y='x', C='value')
    assert isinstance(plot, HeatMap)
    assert plot.kdims == ['y', 'x']


@pytest.mark.lib_render_xfail(
    'ibis', reason='HoloViews: HeatMap of an ibis table fails to render', strict=False
)
def test_y(df, tabular_lib):
    plot = tabular_lib(df).hvplot.heatmap(x='x', y='y', C='value')
    assert isinstance(plot, HeatMap)
    assert plot.kdims == ['x', 'y']
    assert plot.vdims == ['value']


@pandas_and_dask
@pytest.mark.lib_xfail('dask', reason='BUG: heatmap of the index and columns fails with dask')
def test_x_y_default_columns_and_index(tabular_lib):
    df = pd.DataFrame([[1, 2], [3, 4], [5, 6]], columns=['x', 'y'])
    plot = tabular_lib(df).hvplot.heatmap()
    assert_element_equal(
        plot, HeatMap((['x', 'y'], [0, 1, 2], df.values), ['columns', 'index'], 'value')
    )


@pandas_and_dask
def test_x_y_derived_datetime(tabular_lib):
    time_df = pd.DataFrame(
        {
            'time': pd.date_range('1/1/2000', periods=5 * 24, freq='1h', tz='UTC'),
            'temp': np.sin(np.linspace(0, 5 * 2 * np.pi, 5 * 24)).cumsum(),
        }
    )
    plot = tabular_lib(time_df).hvplot.heatmap(x='time.hour', y='time.day', C='temp')
    assert plot.kdims == ['time.hour', 'time.day']
    assert plot.vdims == ['temp']


def test_C(hvplot_pandas):
    df = pd.DataFrame({'x': [1, 2], 'y': ['A', 'B'], 'v1': [1.0, 2.0], 'v2': [3.0, 4.0]})
    plot = df.hvplot.heatmap(x='x', y='y', C='v2')
    assert plot.vdims == ['v2']
    assert list(plot.dimension_values('v2')) == [3.0, 4.0]


def test_C_default_kind(hvplot_pandas):
    # Without C, the remaining column is used.
    df = pd.DataFrame({'x': [1, 2], 'y': ['A', 'B'], 'v': [3.0, 4.0]})
    plot = df.hvplot(kind='heatmap', x='x', y='y')
    assert plot.vdims == ['v']
    assert list(plot.dimension_values('v')) == [3.0, 4.0]


@pytest.mark.xfail(reason='BUG: the heatmap method always passes C=None, which raises')
def test_C_default(hvplot_pandas):
    # The docstring says that a count is used without C.
    df = pd.DataFrame({'x': [1, 2], 'y': ['A', 'B'], 'v': [3.0, 4.0]})
    plot = df.hvplot.heatmap(x='x', y='y')
    assert plot.kdims == ['x', 'y']
    assert len(plot) == 2


def test_reduce_function(hvplot_pandas):
    # Two values in the cell (1, A), reduced into one.
    df = pd.DataFrame({'x': [1, 1, 2], 'y': ['A', 'A', 'B'], 'value': [1.0, 3.0, 5.0]})
    plot = df.hvplot.heatmap(x='x', y='y', C='value', reduce_function=np.mean)
    assert list(plot.dimension_values('value')) == [2.0, 5.0]


def test_logz(df, hvplot_pandas, backend):
    plot = df.hvplot.heatmap(x='x', y='y', C='value', logz=True)
    assert Store.lookup_options(backend, plot, 'plot').kwargs['logz'] is True


@pytest.mark.parametrize('show_values', [True, False])
def test_show_values_matplotlib(df, hvplot_pandas, backend, show_values):
    import holoviews as hv
    import matplotlib.pyplot as plt

    if backend != 'matplotlib':
        pytest.skip('show_values is only supported for matplotlib')

    # hvplot's test suite treats param warnings as exceptions, so any warning
    # about show_values being unrecognized will fail this call.
    plot = df.hvplot.heatmap(x='x', y='y', C='value', show_values=show_values)
    assert Store.lookup_options('matplotlib', plot, 'plot').kwargs['show_values'] is show_values

    fig = hv.render(plot, backend='matplotlib')
    try:
        ax = fig.axes[0]
        cell_texts = [t.get_text() for t in ax.texts]
        if show_values:
            assert cell_texts
        else:
            assert cell_texts == []
    finally:
        plt.close(fig)


def test_show_values_non_matplotlib_warns(df, hvplot_pandas, backend, monkeypatch):
    import param

    if backend == 'matplotlib':
        pytest.skip('Checks non-matplotlib warning')

    monkeypatch.setattr(param.parameterized, 'warnings_as_exceptions', True)
    with pytest.raises(Exception, match='show_values option is only supported'):
        df.hvplot.heatmap(x='x', y='y', C='value', show_values=False)
