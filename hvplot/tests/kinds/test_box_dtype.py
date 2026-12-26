import numpy as np
import pandas as pd
import pytest


@pytest.mark.usefixtures('hvplot_pandas')
@pytest.mark.parametrize('kind', ['box', 'violin'])
@pytest.mark.parametrize('columns', [['a', 'b'], ['b', 'a']])
def test_mixed_dtype_columns_keep_their_values(kind, columns):
    df = pd.DataFrame({'a': [1, 2, 3], 'b': [0.25, np.nan, 0.75]})
    plot = getattr(df.hvplot, kind)(y=columns)
    expected = np.concatenate([df[col].to_numpy(dtype=float) for col in columns])
    np.testing.assert_array_equal(plot.dframe()['value'], expected)
