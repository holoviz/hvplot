from unittest import mock

import holoviews as hv
import numpy as np
import pandas as pd
import pytest
import xarray as xr
from holoviews import DynamicMap, GridSpace, HoloMap, NdLayout, NdOverlay
from holoviews.core.dimension import Dimension
from holoviews.element import Area, Curve, Scatter
from holoviews.testing import assert_data_equal, assert_element_equal

from hvplot.tests._deps import pandas_and_dask, requires
from hvplot.util import is_dask

pytestmark = pytest.mark.usefixtures('hvplot_pandas')


charts = pytest.mark.parametrize(
    ('kind', 'element'), [('line', Curve), ('area', Area), ('scatter', Scatter)]
)


@pytest.fixture
def xy_df():
    return pd.DataFrame([[1, 2], [3, 4], [5, 6]], columns=['x', 'y'])


@pytest.fixture
def cat_df():
    return pd.DataFrame([[1, 2, 'A'], [3, 4, 'B'], [5, 6, 'C']], columns=['x', 'y', 'category'])


@pytest.fixture
def time_df():
    return pd.DataFrame(
        {
            'time': pd.date_range('1/1/2000', periods=10, tz='UTC'),
            'A': [1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
            'B': list('abcdefghij'),
        }
    )


def test_transforms_pandas(rng):
    df = pd.DataFrame({'value': rng.standard_normal(50), 'probability': rng.random(50)})
    percent = hv.dim('probability') * 100
    scatter = df.hvplot.scatter(x='value', y='probability', transforms={'probability': percent})
    assert_data_equal(scatter.data['probability'].values, df['probability'].values * 100)


def test_transforms_xarray(gridded_lib):
    data = np.arange(0, 60).reshape(6, 10)
    da = xr.DataArray(
        data, coords={'y': np.arange(6), 'x': np.arange(10)}, dims=('y', 'x'), name='value'
    )
    img = gridded_lib(da).hvplot.image(transforms={'value': hv.dim('value') * 10})
    assert_data_equal(img.data.value.values, da.data * 10)


@pandas_and_dask
@pytest.mark.lib_xfail(
    'dask', reason='BUG: dt accessor columns with dask fail on mismatched divisions'
)
def test_by_datetime_accessor(tabular_lib, rng):
    dt_df = pd.DataFrame(rng.random(90), index=pd.date_range('2019-01-01', '2019-03-31'))
    plot = tabular_lib(dt_df).hvplot.line('index.dt.day', '0', by='index.dt.month')
    expected = NdOverlay(
        {
            m: Curve((g.index.day, g[0]), 'index.dt.day', '0')
            for m, g in dt_df.groupby(dt_df.index.month)
        },
        'index.dt.month',
    )
    assert_element_equal(plot, expected)


@pandas_and_dask
def test_by_not_in_default_y(tabular_lib, cat_df):
    plot = tabular_lib(cat_df).hvplot.scatter(by='x')
    assert plot.kdims == ['x']
    assert plot[1].kdims == ['index']
    assert plot[1].vdims == ['y']


@pandas_and_dask
@charts
def test_value_label_and_group_label_wide(tabular_lib, xy_df, kind, element):
    df = tabular_lib(xy_df)
    plot = df.hvplot(kind=kind, value_label='Test', group_label='Category')
    expected = NdOverlay(
        {
            'x': element(df, 'index', Dimension('x', label='Test')),
            'y': element(df, 'index', Dimension('y', label='Test')),
        },
        'Category',
    )
    assert_element_equal(plot, expected)


@pandas_and_dask
@pytest.mark.lib_render_xfail(
    'dask', reason='dask: projecting a column through rename_axis(columns=...) fails', strict=False
)
@pytest.mark.parametrize('kind', ['line', 'area', 'scatter'])
def test_group_label_from_columns_name(tabular_lib, xy_df, kind):
    # Not set in place, dask would share the renamed columns with equal frames.
    df = tabular_lib(xy_df).rename_axis(columns='My Name')
    assert df.hvplot(kind=kind).kdims == ['My Name']


@pandas_and_dask
def test_group_label_hist_wide(tabular_lib, xy_df):
    plot = tabular_lib(xy_df).hvplot.hist(group_label='Test')
    assert plot.kdims[0].name == 'Test'


@pandas_and_dask
@pytest.mark.parametrize('kind', ['line', 'area', 'scatter'])
def test_use_index_false_uses_first_cols(tabular_lib, xy_df, kind):
    plot = tabular_lib(xy_df).hvplot(use_index=False, kind=kind)
    assert plot.kdims == ['x']
    assert plot.vdims == ['y']


@pandas_and_dask
def test_groupby_index(tabular_lib, cat_df):
    df = tabular_lib(cat_df.set_index('category'))
    hmap = df.hvplot.scatter(x='x', y='y', groupby='category', dynamic=False)
    assert hmap.kdims == ['category']
    assert hmap.vdims == []
    assert list(hmap.keys()) == ['A', 'B', 'C']
    assert hmap.last.kdims == ['x']
    assert hmap.last.vdims == ['y']


def test_groupby_multiindex_level():
    df = pd.DataFrame({'A': [1, 2, 3, 4], 'B': ['a', 'a', 'b', 'b'], 'C': [0, 1, 2, 1.5]})
    hmap = df.set_index(['A', 'B']).hvplot.scatter(x='A', y='C', groupby='B', dynamic=False)
    assert hmap.kdims == ['B']
    assert hmap.vdims == []
    assert list(hmap.keys()) == ['a', 'b']
    assert hmap.last.kdims == ['A']
    assert hmap.last.vdims == ['C']


def test_sort_date_default(time_df):
    scrambled = time_df.sample(frac=1)
    plot = scrambled.hvplot(x='time')
    assert (plot.data == time_df).all().all()
    assert len(plot.data.time.unique()) == len(plot.data.time)


def test_sort_date_false(time_df):
    scrambled = time_df.sample(frac=1)
    plot = scrambled.hvplot(x='time', sort_date=False)
    assert (plot.data == scrambled).all().all()
    assert len(plot.data.time.unique()) == len(plot.data.time)


def test_sort_date_default_index(time_df):
    df = time_df.set_index('time')
    scrambled = df.sample(frac=1)
    plot = scrambled.hvplot()
    time = plot.data.index
    assert (time == df.index).all()
    assert len(time.unique()) == len(time)


def test_sort_date_false_index(time_df):
    df = time_df.set_index('time')
    scrambled = df.sample(frac=1)
    plot = scrambled.hvplot(sort_date=False)
    time = plot.data.index
    assert (time == scrambled.index).all()
    assert len(time.unique()) == len(time)


def test_sort_date_default_multiindex(time_df):
    df = time_df.set_index(['B', 'time'])
    scrambled = df.sample(frac=1)
    plot = scrambled.hvplot(x='time')
    time = plot.data.index.get_level_values('time')
    assert plot.kdims == ['time']
    assert (time == df.index.get_level_values('time')).all()
    assert len(time.unique()) == len(time)


def test_sort_date_false_multiindex(time_df):
    df = time_df.set_index(['B', 'time'])
    scrambled = df.sample(frac=1)
    plot = scrambled.hvplot(x='time', sort_date=False)
    time = plot.data.index.get_level_values('time')
    assert plot.kdims == ['time']
    assert (time == scrambled.index.get_level_values('time')).all()
    assert len(time.unique()) == len(time)


def test_sort_date_default_multiindex_level0(time_df):
    df = time_df.set_index(['time', 'B'])
    scrambled = df.sample(frac=1)
    plot = scrambled.hvplot()
    time = plot.data.index.get_level_values('time')
    assert plot.kdims == ['time']
    assert (time == df.index.get_level_values('time')).all()
    assert len(time.unique()) == len(time)


def test_sort_date_false_multiindex_level0(time_df):
    df = time_df.set_index(['time', 'B'])
    scrambled = df.sample(frac=1)
    plot = scrambled.hvplot(sort_date=False)
    time = plot.data.index.get_level_values('time')
    assert plot.kdims == ['time']
    assert (time == scrambled.index.get_level_values('time')).all()
    assert len(time.unique()) == len(time)


@pytest.fixture
def unnamed_da():
    return xr.DataArray(np.arange(4).reshape((2, 2)), coords={'y': [0, 1], 'x': [0, 1]})


def test_label_dataarray_unnamed(hvplot_xarray, unnamed_da):
    plot = unnamed_da.hvplot.image(label='test')
    assert plot.vdims[0].name == 'test'


def test_value_label_dataarray_unnamed(hvplot_xarray, unnamed_da):
    plot = unnamed_da.hvplot.image(value_label='test')
    assert plot.vdims[0].name == 'test'


@pytest.fixture
def labelled_da():
    return xr.DataArray(
        [1.0, 2.0, 3.0],
        coords={'t': ('t', [0, 1, 2], {'long_name': 'Time', 'units': 's'})},
        dims='t',
        name='v',
        attrs={'long_name': 'Speed', 'units': 'm/s'},
    )


def test_attr_labels_default(hvplot_xarray, labelled_da):
    plot = labelled_da.hvplot.line()
    assert (plot.kdims[0].label, plot.kdims[0].unit) == ('Time', 's')
    assert (plot.vdims[0].label, plot.vdims[0].unit) == ('Speed', 'm/s')


def test_attr_labels_false(hvplot_xarray, labelled_da):
    plot = labelled_da.hvplot.line(attr_labels=False)
    assert (plot.kdims[0].label, plot.kdims[0].unit) == ('t', None)
    assert (plot.vdims[0].label, plot.vdims[0].unit) == ('v', None)


def test_dynamic_default(cat_df):
    plot = cat_df.hvplot.scatter('x', 'y', groupby='category')
    assert isinstance(plot, DynamicMap)
    assert plot.kdims == ['category']


def test_dynamic_false(cat_df):
    plot = cat_df.hvplot.scatter('x', 'y', groupby='category', dynamic=False)
    assert type(plot) is HoloMap
    assert list(plot.keys()) == ['A', 'B', 'C']


def test_fields_rename(cat_df):
    plot = cat_df.hvplot.scatter('x', 'y', fields={'x': 'X', 'y': 'Y'})
    assert plot.kdims == ['X']
    assert plot.vdims == ['Y']


def test_fields_dimension(cat_df):
    plot = cat_df.hvplot.scatter('x', 'y', fields={'y': hv.Dimension('Y', label='Why', unit='m')})
    assert plot.vdims[0].name == 'Y'
    assert (plot.vdims[0].label, plot.vdims[0].unit) == ('Why', 'm')


@pytest.mark.xfail(reason='BUG: fields renaming x or y breaks groupby (and row/col)')
def test_fields_with_groupby(cat_df):
    plot = cat_df.hvplot.scatter('x', 'y', groupby='category', dynamic=False, fields={'y': 'Y'})
    assert plot.last.vdims == ['Y']


def test_kind_default(cat_df):
    assert isinstance(cat_df.hvplot('x', 'y'), Curve)


def test_kind(cat_df):
    assert isinstance(cat_df.hvplot('x', 'y', kind='scatter'), Scatter)


def _spy_persist(ddf):
    # autospec so the mock receives `self`, side_effect so the data is really persisted.
    return mock.patch.object(type(ddf), 'persist', autospec=True, side_effect=type(ddf).persist)


@pytest.mark.parametrize('tabular_lib', ['dask'], indirect=True)
def test_persist(tabular_lib, xy_df):
    ddf = tabular_lib(xy_df)
    with _spy_persist(ddf) as persist:
        plot = ddf.hvplot.scatter('x', 'y', persist=True)
    persist.assert_called_once()
    pd.testing.assert_frame_equal(plot.data.compute(), xy_df)


@pytest.mark.parametrize('tabular_lib', ['dask'], indirect=True)
def test_persist_default_false(tabular_lib, xy_df):
    ddf = tabular_lib(xy_df)
    with _spy_persist(ddf) as persist:
        ddf.hvplot.scatter('x', 'y')
    persist.assert_not_called()


@requires('dask')
def test_persist_xarray_with_use_dask(hvplot_xarray, labelled_da):
    ddf = labelled_da.to_dataset().to_dask_dataframe()
    with _spy_persist(ddf) as persist:
        plot = labelled_da.to_dataset().hvplot.line('t', 'v', use_dask=True, persist=True)
    persist.assert_called_once()
    assert is_dask(plot.data)


def test_row(cat_df):
    plot = cat_df.hvplot.scatter('x', 'y', row='category')
    assert isinstance(plot, GridSpace)
    assert plot.kdims == ['category']
    assert list(plot.keys()) == ['A', 'B', 'C']
    assert_element_equal(plot['B'], Scatter(cat_df.iloc[[1]], 'x', ['y']))


@pytest.mark.xfail(reason='BUG: row lays the facets out horizontally')
def test_row_layout(cat_df):
    plot = cat_df.hvplot.scatter('x', 'y', row='category')
    grid_plot = hv.renderer('bokeh').get_plot(plot)
    assert (grid_plot.rows, grid_plot.cols) == (3, 1)


@pytest.fixture
def two_cat_df():
    return pd.DataFrame(
        {
            'x': [1, 2, 3, 4],
            'y': [5, 6, 7, 8],
            'r': ['a', 'b', 'c', 'a'],
            'c': ['u', 'u', 'v', 'v'],
        }
    )


@pytest.mark.xfail(reason='BUG: row and col are swapped in the grid layout')
def test_row_and_col_layout(two_cat_df):
    plot = two_cat_df.hvplot.scatter('x', 'y', row='r', col='c')
    grid_plot = hv.renderer('bokeh').get_plot(plot)
    assert (grid_plot.rows, grid_plot.cols) == (3, 2)


def test_col(cat_df):
    plot = cat_df.hvplot.scatter('x', 'y', col='category')
    assert isinstance(plot, GridSpace)
    assert plot.kdims == ['category']
    assert list(plot.keys()) == ['A', 'B', 'C']
    assert_element_equal(plot['B'], Scatter(cat_df.iloc[[1]], 'x', ['y']))


def test_col_layout(cat_df):
    plot = cat_df.hvplot.scatter('x', 'y', col='category')
    grid_plot = hv.renderer('bokeh').get_plot(plot)
    assert (grid_plot.rows, grid_plot.cols) == (1, 3)


def test_row_and_col_with_by_sparse_cells():
    df = pd.DataFrame(
        {
            'date': pd.to_datetime(['2023-05-18', '2024-06-01', '2024-07-21']),
            'type': ['B', 'B', 'B'],
            'value': [4, 8, 8],
            'date_year': [2023, 2024, 2024],
            'date_month': [5, 6, 7],
        }
    )
    plot = df.hvplot.scatter(x='date', y='value', by='type', row='date_year', col='date_month')
    assert isinstance(plot, GridSpace)
    fig = hv.render(plot, backend='bokeh')
    assert fig is not None


def test_subplots(cat_df):
    plot = cat_df.hvplot.scatter('x', 'y', by='category', subplots=True)
    assert isinstance(plot, NdLayout)
    assert plot.kdims == ['category']
    assert list(plot.keys()) == ['A', 'B', 'C']


def test_subplots_default_false(cat_df):
    plot = cat_df.hvplot.scatter('x', 'y', by='category')
    assert isinstance(plot, NdOverlay)


@requires('dask')
def test_use_dask(hvplot_xarray, labelled_da):
    plot = labelled_da.to_dataset().hvplot.line('t', 'v', use_dask=True)
    assert is_dask(plot.data)
    pd.testing.assert_frame_equal(
        plot.data.compute(), labelled_da.to_dataframe().reset_index(), check_dtype=False
    )


def test_use_dask_default_false(hvplot_xarray, labelled_da):
    plot = labelled_da.to_dataset().hvplot.line('t', 'v')
    assert isinstance(plot.data, pd.DataFrame)


@pytest.fixture
def abc_df():
    return pd.DataFrame(
        {
            'x': [1, 2, 3, 4],
            'y': [5, 6, 7, 8],
            'z': [9, 10, 11, 12],
            'a': ['u', 'u', 'v', 'v'],
            'b': ['p', 'q', 'p', 'q'],
        }
    )


@pytest.fixture
def cube_da():
    """A (t, y, x) DataArray with 2 time steps."""
    return xr.DataArray(
        np.arange(18.0).reshape(2, 3, 3),
        coords={'t': [0, 1], 'y': [0, 1, 2], 'x': [0, 1, 2]},
        dims=('t', 'y', 'x'),
        name='v',
    )


def test_label_tabular(abc_df):
    assert abc_df.hvplot.scatter('x', 'y', label='foo').label == 'foo'


def test_label_wide(abc_df):
    plot = abc_df.hvplot.scatter('x', ['y', 'z'], label='foo')
    assert [el.label for el in plot] == ['foo', 'foo']


def test_label_by(abc_df):
    plot = abc_df.hvplot.scatter('x', 'y', by='a', label='foo')
    assert [el.label for el in plot] == ['foo', 'foo']


def test_label_and_title(abc_df):
    plot = abc_df.hvplot.scatter('x', 'y', label='foo', title='bar')
    assert plot.label == 'foo'
    assert hv.Store.lookup_options('bokeh', plot, 'plot').kwargs['title'] == 'bar'


def test_by_multiple_columns(abc_df):
    plot = abc_df.hvplot.scatter('x', 'y', by=['a', 'b'])
    assert isinstance(plot, NdOverlay)
    assert plot.kdims == ['a', 'b']
    assert list(plot.keys()) == [('u', 'p'), ('u', 'q'), ('v', 'p'), ('v', 'q')]


def test_groupby_multiple_columns(abc_df):
    plot = abc_df.hvplot.scatter('x', 'y', groupby=['a', 'b'], dynamic=False)
    assert type(plot) is HoloMap
    assert plot.kdims == ['a', 'b']
    assert list(plot.keys()) == [('u', 'p'), ('u', 'q'), ('v', 'p'), ('v', 'q')]


def test_by_gridded(gridded_lib, cube_da):
    plot = gridded_lib(cube_da).hvplot.image('x', 'y', by='t')
    assert isinstance(plot, NdOverlay)
    assert plot.kdims == ['t']
    assert list(plot.keys()) == [0, 1]


def test_subplots_gridded(hvplot_xarray, cube_da):
    plot = cube_da.hvplot.image('x', 'y', by='t', subplots=True)
    assert isinstance(plot, NdLayout)
    assert plot.kdims == ['t']
    assert list(plot.keys()) == [0, 1]


@pytest.mark.parametrize('facet', ['row', 'col'])
def test_row_col_gridded(hvplot_xarray, cube_da, facet):
    plot = cube_da.hvplot.image('x', 'y', **{facet: 't'})
    assert isinstance(plot, GridSpace)
    assert plot.kdims == ['t']
    assert list(plot.keys()) == [0, 1]


def test_groupby_not_found_error(abc_df):
    with pytest.raises(ValueError, match='could not be found'):
        abc_df.hvplot.scatter('x', 'y', groupby='nope')


def test_groupby_not_found_error_gridded(hvplot_xarray, cube_da):
    with pytest.raises(ValueError, match='could not be found'):
        cube_da.hvplot.image('x', 'y', groupby='nope')


def test_dynamic_multiple_z(hvplot_xarray, cube_da):
    ds = xr.Dataset({'a': cube_da.isel(t=0, drop=True), 'b': cube_da.isel(t=1, drop=True)})
    plot = ds.hvplot.image('x', 'y', z=['a', 'b'])
    assert isinstance(plot, DynamicMap)
    assert plot.kdims == ['Variable']


def test_transforms_with_groupby(abc_df):
    plot = abc_df.hvplot.scatter(
        'x', 'y', groupby='a', dynamic=False, transforms={'y': hv.dim('y') * 2}
    )
    assert_data_equal(plot.last.data['y'].values, np.array([14, 16]))


def test_fields_dict_with_label_and_unit(abc_df):
    plot = abc_df.hvplot.scatter('x', 'y', fields={'y': {'label': 'Why', 'unit': 'm'}})
    assert (plot.vdims[0].label, plot.vdims[0].unit) == ('Why', 'm')


def test_fields_tuple(abc_df):
    plot = abc_df.hvplot.scatter('x', 'y', fields={'y': ('Y', 'Why')})
    assert plot.vdims[0].name == 'Y'
    assert plot.vdims[0].label == 'Why'


def test_fields_with_attr_labels(hvplot_xarray, labelled_da):
    plot = labelled_da.hvplot.line(fields={'v': 'V'})
    assert plot.vdims[0].name == 'V'
    assert (plot.vdims[0].label, plot.vdims[0].unit) == ('Speed', 'm/s')
