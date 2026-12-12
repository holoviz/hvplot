"""Regression tests for the Examples sections restored to plotting method
docstrings (https://github.com/holoviz/hvplot/issues/1627), and for the
``scripts/sync_docstring_examples.py`` script that keeps them in sync with
the reference notebooks.
"""

import ast
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SCRIPT_PATH = REPO_ROOT / 'scripts' / 'sync_docstring_examples.py'


def _load_sync_module():
    """Import scripts/sync_docstring_examples.py without requiring `scripts`
    to be an installed/importable package."""
    spec = importlib.util.spec_from_file_location('sync_docstring_examples', SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault('sync_docstring_examples', module)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope='module')
def sync():
    return _load_sync_module()


# ---------------------------------------------------------------------------
# 1. Every targeted plotting method actually exposes a populated Examples
#    section in its *source* docstring (not a runtime-patched one), and the
#    rest of the docstring (Parameters, Returns, References, ...) is intact.
# ---------------------------------------------------------------------------


def _docstring_of(sync, target):
    source = target.file.read_text(encoding='utf-8')
    tree = ast.parse(source)
    doc_node = sync._find_docstring_node(tree, target.cls, target.method)
    return doc_node.value


@pytest.mark.parametrize(
    'target',
    _load_sync_module().TARGETS,
    ids=lambda t: f'{t.cls}.{t.method}' if t.cls else t.method,
)
def test_target_has_examples_section(sync, target):
    doc = _docstring_of(sync, target)
    assert re.search(r'\n[ \t]*Examples\n[ \t]*-{3,}[ \t]*\n', doc), (
        f'{target.method} is missing an "Examples" section header in its docstring.'
    )


@pytest.mark.parametrize(
    'target',
    _load_sync_module().TARGETS,
    ids=lambda t: f'{t.cls}.{t.method}' if t.cls else t.method,
)
def test_examples_section_is_not_empty_or_malformed(sync, target):
    doc = _docstring_of(sync, target)
    match = re.search(r'\n[ \t]*Examples\n[ \t]*-{3,}[ \t]*\n(.*)\Z', doc, re.DOTALL)
    assert match, f'Could not isolate the Examples section body for {target.method}.'
    body = match.group(1).strip()
    assert body, f'{target.method} has an empty Examples section.'
    assert '.. code-block:: python' in body, (
        f"{target.method}'s Examples section has no runnable code block."
    )
    # The code block must contain at least one non-blank, non-comment line.
    code_lines = body.split('.. code-block:: python', 1)[1].splitlines()
    assert any(line.strip() and not line.strip().startswith('#') for line in code_lines), (
        f'{target.method} has a code block with no actual code in it.'
    )


@pytest.mark.parametrize(
    'target',
    _load_sync_module().TARGETS,
    ids=lambda t: f'{t.cls}.{t.method}' if t.cls else t.method,
)
def test_first_example_code_does_not_use_sampledata(sync, target):
    doc = _docstring_of(sync, target)
    match = re.search(r'\.\. code-block:: python\n\n(.*)\Z', doc, re.DOTALL)
    assert match
    code = match.group(1)
    assert not sync.first_example_needs_sampledata(code), (
        f"{target.method}'s synced Examples code depends on sampledata/hvsampledata, "
        'which is not allowed for the first example in a docstring.'
    )


@pytest.mark.parametrize(
    'target',
    _load_sync_module().TARGETS,
    ids=lambda t: f'{t.cls}.{t.method}' if t.cls else t.method,
)
def test_existing_docstring_sections_are_preserved(sync, target):
    """A couple of representative existing sections must still be present
    (we don't assert on every one, since not all methods have the same
    sections, but Parameters/Returns are universal across these methods)."""
    doc = _docstring_of(sync, target)
    for section in ('Parameters', 'Returns'):
        assert re.search(rf'\n[ \t]*{section}\n[ \t]*-{{3,}}[ \t]*\n', doc), (
            f'{target.method} lost its {section!r} section.'
        )


@pytest.mark.parametrize(
    'target',
    _load_sync_module().TARGETS,
    ids=lambda t: f'{t.cls}.{t.method}' if t.cls else t.method,
)
def test_examples_is_the_last_docstring_section(sync, target):
    """Numpydoc convention: Examples is always the final section."""
    doc = _docstring_of(sync, target)
    headers = list(sync._SECTION_HEADER_RE.finditer(doc))
    assert headers, f'{target.method} has no recognizable numpydoc sections at all.'
    assert headers[-1].group(2) == 'Examples', (
        f'{target.method} has content after its Examples section: {headers[-1].group(2)!r}.'
    )


# ---------------------------------------------------------------------------
# 2. The source files (core.py and the standalone plotting functions) must
#    still be valid, importable Python after being patched.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    'relative_path',
    [
        'hvplot/plotting/core.py',
        'hvplot/plotting/andrews_curves.py',
        'hvplot/plotting/lag_plot.py',
        'hvplot/plotting/parallel_coordinates.py',
        'hvplot/plotting/scatter_matrix.py',
    ],
)
def test_patched_file_is_valid_python(relative_path):
    source = (REPO_ROOT / relative_path).read_text(encoding='utf-8')
    ast.parse(source)  # raises SyntaxError if this is broken


def test_core_module_still_imports_and_has_examples():
    """End-to-end smoke test: the real, imported method docstring (as seen
    by help()/IDEs) contains the Examples section -- not just the source
    text we inspected above."""
    from hvplot.plotting import core

    assert 'Examples' in core.hvPlotTabular.line.__doc__
    assert 'Examples' in core.hvPlotTabular.scatter.__doc__


# ---------------------------------------------------------------------------
# 3. The sync script itself: notebook extraction and idempotency.
# ---------------------------------------------------------------------------


def test_extract_first_example_handles_single_cell_structure(sync, tmp_path):
    """'## Examples' and the first '### Sub-heading' + prose share one cell
    (e.g. hvPlot.line's notebook), followed directly by the code cell."""
    notebook = {
        'cells': [
            {
                'cell_type': 'markdown',
                'source': ['## Examples\n', '\n', '### Basic example\n', '\n', 'Some prose.'],
            },
            {'cell_type': 'code', 'source': ['df.hvplot.line()']},
            {'cell_type': 'markdown', 'source': ['### A second example']},
            {'cell_type': 'code', 'source': ['df.hvplot.line(y="other")']},
        ]
    }
    path = tmp_path / 'fake.ipynb'
    path.write_text(json.dumps(notebook))
    intro, code = sync.extract_first_example(path)
    assert 'Basic example' in intro
    assert 'Some prose.' in intro
    assert code == 'df.hvplot.line()'
    assert 'second example' not in intro


def test_extract_first_example_handles_split_cell_structure(sync, tmp_path):
    """'## Examples' alone in one cell, then a separate markdown cell with
    the sub-heading and prose, then the code cell (e.g. hvPlot.bar)."""
    notebook = {
        'cells': [
            {'cell_type': 'markdown', 'source': '## Examples'},
            {'cell_type': 'markdown', 'source': '### Simple bar plot\n\nMore prose.'},
            {'cell_type': 'code', 'source': 'df.hvplot.bar()'},
        ]
    }
    path = tmp_path / 'fake.ipynb'
    path.write_text(json.dumps(notebook))
    intro, code = sync.extract_first_example(path)
    assert 'Simple bar plot' in intro
    assert 'More prose.' in intro
    assert code == 'df.hvplot.bar()'


def test_extract_first_example_returns_none_without_examples_header(sync, tmp_path):
    notebook = {
        'cells': [
            {'cell_type': 'markdown', 'source': '# hvPlot.density\n\nAn alias for kde.'},
        ]
    }
    path = tmp_path / 'fake.ipynb'
    path.write_text(json.dumps(notebook))
    assert sync.extract_first_example(path) is None


def test_extract_first_example_raises_on_missing_code_cell(sync, tmp_path):
    notebook = {
        'cells': [
            {'cell_type': 'markdown', 'source': '## Examples\n\n### Only prose, no code'},
        ]
    }
    path = tmp_path / 'fake.ipynb'
    path.write_text(json.dumps(notebook))
    with pytest.raises(sync.SyncError, match='no code cell follows'):
        sync.extract_first_example(path)


def test_extract_first_example_raises_on_invalid_python(sync, tmp_path):
    notebook = {
        'cells': [
            {'cell_type': 'markdown', 'source': '## Examples'},
            {'cell_type': 'code', 'source': 'this is not : valid python ::'},
        ]
    }
    path = tmp_path / 'fake.ipynb'
    path.write_text(json.dumps(notebook))
    with pytest.raises(sync.SyncError, match='not valid Python'):
        sync.extract_first_example(path)


def test_extract_first_example_raises_on_missing_notebook(sync, tmp_path):
    with pytest.raises(sync.SyncError, match='not found'):
        sync.extract_first_example(tmp_path / 'does-not-exist.ipynb')


def test_first_example_needs_sampledata_detects_both_spellings(sync):
    assert sync.first_example_needs_sampledata('df = hvplot.sampledata.penguins("pandas")')
    assert sync.first_example_needs_sampledata('import hvsampledata')
    assert not sync.first_example_needs_sampledata('df = pd.DataFrame({"x": [1, 2, 3]})')


def test_markdown_to_docstring_text_conversions(sync):
    text = sync.markdown_to_docstring_text(
        '### Basic plot\n\nSee the [user guide](https://example.com/guide) and use `kind`.'
    )
    assert text.startswith('Basic plot')
    assert '[user guide]' not in text
    assert '(https://example.com/guide)' not in text
    assert 'user guide' in text
    assert '``kind``' in text


def test_markdown_to_docstring_text_normalizes_typographic_punctuation(sync):
    text = sync.markdown_to_docstring_text('Here\u2019s a \u201cquoted\u201d example.')
    assert '\u2019' not in text
    assert '\u201c' not in text
    assert '\u201d' not in text
    assert 'Here\'s a "quoted" example.' == text


def test_markdown_to_docstring_text_strips_myst_admonitions(sync):
    text = sync.markdown_to_docstring_text(':::{note}\nSomething to flag.\n:::\n\nRegular prose.')
    assert ':::' not in text
    assert 'Regular prose.' in text


def test_patch_docstring_text_appends_examples_when_absent(sync):
    doc_source = (
        '"""\n'
        '        Summary.\n\n'
        '        Parameters\n'
        '        ----------\n'
        '        x : int\n'
        '            A parameter.\n'
        '        """'
    )
    examples_section = (
        '        Examples\n        --------\n        .. code-block:: python\n\n            pass\n'
    )
    new_source = sync.patch_docstring_text(doc_source, examples_section, '        ')
    assert 'Examples' in new_source
    assert new_source.endswith('        """')
    ast.parse('def f():\n' + '    ' + new_source)  # must still be valid Python


def test_patch_docstring_text_replaces_existing_examples_section(sync):
    doc_source = (
        '"""\n'
        '        Summary.\n\n'
        '        Parameters\n'
        '        ----------\n'
        '        x : int\n'
        '            A parameter.\n\n'
        '        Examples\n'
        '        --------\n'
        '        OLD CONTENT THAT SHOULD BE GONE\n'
        '        """'
    )
    examples_section = (
        '        Examples\n        --------\n        .. code-block:: python\n\n            pass\n'
    )
    new_source = sync.patch_docstring_text(doc_source, examples_section, '        ')
    assert 'OLD CONTENT THAT SHOULD BE GONE' not in new_source
    assert new_source.count('Examples') == 1
    assert new_source.endswith('        """')


def test_patch_docstring_text_is_idempotent(sync):
    """Applying the same examples_section twice in a row produces the exact
    same text the second time (replace-path == append-path's output)."""
    doc_source = (
        '"""\n'
        '        Summary.\n\n'
        '        Parameters\n'
        '        ----------\n'
        '        x : int\n'
        '            A parameter.\n'
        '        """'
    )
    examples_section = (
        '        Examples\n        --------\n        .. code-block:: python\n\n            pass\n'
    )
    once = sync.patch_docstring_text(doc_source, examples_section, '        ')
    twice = sync.patch_docstring_text(once, examples_section, '        ')
    assert once == twice


def test_sync_is_idempotent_on_the_real_repository(sync):
    """The defining regression test for requirement 5: running the script
    against the actual, already-synced repository must report no changes."""
    changed_targets = []
    for target in sync.TARGETS:
        try:
            changed = sync.sync_target(target, check=True)
        except sync.SyncError as exc:  # pragma: no cover - should not happen
            pytest.fail(f'{target.method} raised unexpectedly: {exc}')
        if changed:
            changed_targets.append(
                f'{target.cls}.{target.method}' if target.cls else target.method
            )

    assert not changed_targets, (
        f'The repository is not in sync with its notebooks for: {changed_targets}. '
        'Run `python scripts/sync_docstring_examples.py`.'
    )


def test_all_notebooks_referenced_by_targets_exist(sync):
    missing = [str(t.notebook) for t in sync.TARGETS if not t.notebook.exists()]
    assert not missing, f'TARGETS references notebooks that do not exist: {missing}'
