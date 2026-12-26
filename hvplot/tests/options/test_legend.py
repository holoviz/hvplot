import numpy as np
import pandas as pd
import pytest
from holoviews import Store, render, renderer

from hvplot.tests._deps import pandas_and_dask, requires

pytestmark = pytest.mark.usefixtures('hvplot_pandas')


@pytest.fixture
def df():
    return pd.DataFrame(
        [[1, 2, 'A', 0.1], [3, 4, 'B', 0.2], [5, 6, 'C', 0.3]],
        columns=['x', 'y', 'category', 'number'],
    )


@pytest.fixture
def xy_df():
    return pd.DataFrame([[1, 2], [3, 4], [5, 6]], columns=['x', 'y'])


legend_position_backends = pytest.mark.parametrize(
    'backend',
    [
        'bokeh',
        'matplotlib',
        pytest.param(
            'plotly',
            marks=pytest.mark.xfail(
                reason='HoloViews: plotly has no legend_position option',
                raises=KeyError,
                strict=False,
            ),
        ),
    ],
    indirect=True,
)


@pandas_and_dask
@legend_position_backends
def test_legend_scatter_c(tabular_lib, df, backend):
    plot = tabular_lib(df).hvplot.scatter('x', 'y', c='category', legend='left')
    opts = Store.lookup_options(backend, plot, 'plot')
    assert opts.kwargs['legend_position'] == 'left'


@pandas_and_dask
@legend_position_backends
def test_legend_hist_by(tabular_lib, df, backend):
    plot = tabular_lib(df).hvplot.hist('y', by='category', legend='left')
    opts = Store.lookup_options(backend, plot, 'plot')
    assert opts.kwargs['legend_position'] == 'left'


@pandas_and_dask
@pytest.mark.parametrize('kind', ['line', 'area', 'scatter'])
def test_legend_wide(tabular_lib, xy_df, kind):
    df = tabular_lib(xy_df)
    plot = df.hvplot(kind=kind, value_label='Test', group_label='Category', legend='left')
    opts = Store.lookup_options('bokeh', plot, 'plot')
    assert opts.kwargs['legend_position'] == 'left'


@pandas_and_dask
@pytest.mark.parametrize('kind', ['line', 'area', 'scatter'])
def test_legend_by_index(tabular_lib, xy_df, kind):
    plot = tabular_lib(xy_df).hvplot(x='index', y='y', by='x', kind=kind, legend='left')
    opts = Store.lookup_options('bokeh', plot, 'plot')
    assert opts.kwargs['legend_position'] == 'left'


# The docs show it for bokeh and matplotlib only (doc/ref/plotting_options/legend.ipynb).
@pytest.mark.parametrize('backend', ['bokeh', 'matplotlib'], indirect=True)
def test_legend_cols(df, backend):
    plot = df.hvplot.scatter('x', 'y', by='category', legend_cols=2)
    opts = Store.lookup_options(backend, plot, 'plot')
    assert opts.kwargs['legend_cols'] == 2


# The docs show it for bokeh and matplotlib only (doc/ref/plotting_options/legend.ipynb).
@pytest.mark.parametrize(
    ('backend', 'legend_opts'),
    [('bokeh', {'spacing': 20}), ('matplotlib', {'labelspacing': 2})],
    indirect=['backend'],
)
def test_legend_opts(df, backend, legend_opts):
    plot = df.hvplot.scatter('x', 'y', by='category', legend_opts=legend_opts)
    opts = Store.lookup_options(backend, plot, 'plot')
    assert opts.kwargs['legend_opts'] == legend_opts


@pytest.mark.parametrize(
    'position',
    ['top_right', 'top_left', 'bottom_left', 'bottom_right', 'right', 'left', 'top', 'bottom'],
)
@legend_position_backends
def test_legend_position(df, backend, position):
    plot = df.hvplot.scatter('x', 'y', by='category', legend=position)
    opts = Store.lookup_options(backend, plot, 'plot')
    assert opts.kwargs['legend_position'] == position
    assert opts.kwargs['show_legend'] is True


def test_legend_false(df, backend):
    plot = df.hvplot.scatter('x', 'y', by='category', legend=False)
    opts = Store.lookup_options(backend, plot, 'plot')
    assert opts.kwargs['show_legend'] is False


def test_legend_invalid_error(df):
    with pytest.raises(ValueError, match='The legend option should be a boolean'):
        df.hvplot.scatter('x', 'y', by='category', legend='middle')


@requires('datashader')
@pytest.mark.slow
@pytest.mark.parametrize('dynamic', [True, False])
def test_legend_color_overlay(df, dynamic):
    from bokeh.models import Image, Scatter

    opts = {'rasterize': True, 'dynamic': dynamic, 'colorbar': False}
    a = df.hvplot.scatter('x', 'y', label='A', legend_color='#123456', **opts)
    b = df.hvplot.scatter('x', 'y', label='B', legend_color=(50, 100, 200), **opts)

    plot = renderer('bokeh').get_plot(a * b)
    if dynamic:
        plot.update(())
        plot.update(())
    fig = plot.state
    items = fig.legend[0].items
    assert len(items) == 2
    for item, color in zip(items, ['#123456', (50, 100, 200)], strict=True):
        image, swatch = item.renderers
        assert isinstance(image.glyph, Image)
        assert isinstance(swatch.glyph, Scatter)
        assert swatch.glyph.fill_color == color
        assert swatch.glyph.marker == 'square'
        for axis in ['x', 'y']:
            np.testing.assert_equal(swatch.data_source.data[axis], [np.nan])


@requires('datashader')
@pytest.mark.slow
def test_legend_color_without_legend(df):
    plot = df.hvplot.scatter('x', 'y', rasterize=True, legend=False, legend_color='red')
    fig = render(plot)
    assert not fig.legend
    assert len(fig.renderers) == 1


def test_legend_color_requires_rasterize(df):
    with pytest.raises(ValueError, match='legend_color requires'):
        df.hvplot.scatter('x', 'y', legend_color='red')


@requires('datashader')
def test_legend_color_invalid(df):
    with pytest.raises(ValueError):
        df.hvplot.scatter('x', 'y', rasterize=True, legend_color='not-a-color')


@requires('datashader')
@pytest.mark.slow
def test_legend_color_one_layer(df):
    a = df.hvplot.line('x', 'y', label='A', rasterize=True, legend_color='red')
    b = df.hvplot.line('x', 'number', label='B', rasterize=True)
    fig = render(a * b)
    assert [len(item.renderers) for item in fig.legend[0].items] == [2, 1]


@requires('datashader')
@pytest.mark.parametrize('backend', ['matplotlib'], indirect=True)
def test_legend_color_backend(df, backend):
    with pytest.raises(ValueError, match='Bokeh'):
        df.hvplot.scatter('x', 'y', rasterize=True, legend_color='red')
