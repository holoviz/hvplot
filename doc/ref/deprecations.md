# Deprecations and Removals

List of currently deprecated APIs:

| Warning | Description |
|-|-|
| `FutureWarning` | support for the [experimental Fugue integration](https://github.com/holoviz/hvplot/issues/1705). |
| `FutureWarning` since `0.13.0` | support for the Intake data source and intake util functions. |
| `FutureWarning` since `0.13.0` | `sample_data` module that required the `intake` package, use `sampledata` instead that requires `hvsampledata`. |
| `FutureWarning` since `0.13.0` | support for the Streamz data source. |
| `DeprecationWarning` since `0.12.0` | `hover_formatters` argument, use `hover_tooltips` instead. |
| `FutureWarning` since `0.12.0` | Passing DuckDB objects to `hvplot.plotting.plot`, use `import hvplot.duckdb` instead. |
| `FutureWarning` since `0.12.0` | `debug` argument |

List (created after the release of version `0.12.0`) of removed APIs:

| Removed in | Warning | Description |
|-|-|-|
| | | |
