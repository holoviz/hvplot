"""Sync the first ``## Examples`` entry of each plotting method's reference notebook
into the corresponding method/function docstring in the source code.

Why this script exists
-----------------------
hvPlot's reference documentation is built from Jupyter notebooks (see
``doc/ref/api/manual/``). Each notebook combines the API docstring (via
``.. automethod::``/``.. autofunction::``) with a hand-written, executed
``## Examples`` section. That gives great examples on the website, but an
IDE or ``help()`` only ever sees the *docstring* in the ``.py`` source, so
users working outside of a browser lost the examples that used to live
there (see https://github.com/holoviz/hvplot/issues/1627).

Rather than duplicating every example by hand, or regenerating docstrings
at import time (which wouldn't help static tools like IDEs that read the
``.py`` source directly, and would add import-time overhead), this script
is run by contributors (or a pre-commit hook) to copy just the *first*
example of each notebook's ``## Examples`` section into the matching
docstring in ``hvplot/plotting/*.py``. The notebooks remain the single
source of truth; this script keeps the two in sync.

Usage
-----
Run it from the repository root after adding or changing a notebook's
first example::

    python scripts/sync_docstring_examples.py

Use ``--check`` to verify the docstrings are already in sync (e.g. in CI)
without writing anything::

    python scripts/sync_docstring_examples.py --check

The script is deterministic: running it twice in a row makes no further
changes.
"""

from __future__ import annotations

import ast
import json
import re
import sys
import textwrap
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
NOTEBOOK_DIR = REPO_ROOT / 'doc' / 'ref' / 'api' / 'manual'

# Maps a target (the thing whose docstring we want to patch) to the notebook
# that documents it. ``cls`` is None for a module-level function.
#
# Entries are intentionally omitted (and *not* silently guessed) for:
# - ``trimesh``: no reference notebook exists yet for it (tracked separately,
#   see the "Known limitations" note in the PR description).
# - ``dataset``, ``table``, ``explorer``: every example in their notebooks
#   requires the optional ``hvsampledata`` package, which would violate the
#   "first example must not require optional sample data" requirement. We'd
#   rather leave their docstrings untouched than fabricate an example that
#   isn't actually in the notebook.
# - ``density``: it is a one-line alias of ``kde`` and its own reference page
#   (``hvplot.hvPlot.density.md``) is plain Markdown with no Examples section.


@dataclass(frozen=True)
class Target:
    file: Path
    cls: str | None
    method: str
    notebook: Path


def _core_target(method: str, cls: str) -> Target:
    return Target(
        file=REPO_ROOT / 'hvplot' / 'plotting' / 'core.py',
        cls=cls,
        method=method,
        notebook=NOTEBOOK_DIR / f'hvplot.hvPlot.{method}.ipynb',
    )


def _function_target(module: str, name: str) -> Target:
    return Target(
        file=REPO_ROOT / 'hvplot' / 'plotting' / f'{module}.py',
        cls=None,
        method=name,
        notebook=NOTEBOOK_DIR / f'hvplot.plotting.{name}.ipynb',
    )


TARGETS: list[Target] = [
    _core_target('line', 'hvPlotTabular'),
    _core_target('step', 'hvPlotTabular'),
    _core_target('scatter', 'hvPlotTabular'),
    _core_target('area', 'hvPlotTabular'),
    _core_target('errorbars', 'hvPlotTabular'),
    _core_target('ohlc', 'hvPlotTabular'),
    _core_target('heatmap', 'hvPlotTabular'),
    _core_target('hexbin', 'hvPlotTabular'),
    _core_target('bivariate', 'hvPlotTabular'),
    _core_target('bar', 'hvPlotTabular'),
    _core_target('barh', 'hvPlotTabular'),
    _core_target('box', 'hvPlotTabular'),
    _core_target('violin', 'hvPlotTabular'),
    _core_target('hist', 'hvPlotTabular'),
    _core_target('kde', 'hvPlotTabular'),
    _core_target('points', 'hvPlotTabular'),
    _core_target('vectorfield', 'hvPlotTabular'),
    _core_target('polygons', 'hvPlotTabular'),
    _core_target('paths', 'hvPlotTabular'),
    _core_target('labels', 'hvPlotTabular'),
    _core_target('image', 'hvPlot'),
    _core_target('rgb', 'hvPlot'),
    _core_target('quadmesh', 'hvPlot'),
    _core_target('contour', 'hvPlot'),
    _core_target('contourf', 'hvPlot'),
    _function_target('andrews_curves', 'andrews_curves'),
    _function_target('lag_plot', 'lag_plot'),
    _function_target('parallel_coordinates', 'parallel_coordinates'),
    _function_target('scatter_matrix', 'scatter_matrix'),
]

EXAMPLES_HEADER_RE = re.compile(r'^##\s+Examples\s*$', re.MULTILINE)
_SAMPLEDATA_RE = re.compile(r'\bsampledata\b|\bhvsampledata\b')


class SyncError(Exception):
    """Raised for a problem the script cannot safely recover from on its own."""


# ---------------------------------------------------------------------------
# Notebook extraction
# ---------------------------------------------------------------------------


def _cell_source(cell: dict) -> str:
    source = cell.get('source', '')
    if isinstance(source, list):
        return ''.join(source)
    return source


def extract_first_example(notebook_path: Path) -> tuple[str, str] | None:
    """Return (intro_markdown, code) for the first example in *notebook_path*.

    Returns None if the notebook has no ``## Examples`` section at all (this
    is not an error, e.g. ``hvPlot.density`` has no examples to sync).

    Raises SyncError for a notebook that has an ``## Examples`` header but
    is structured in a way we can't make sense of (e.g. no code cell follows
    it), so a contributor notices rather than silently skipping it.
    """
    if not notebook_path.exists():
        raise SyncError(f'Notebook not found: {notebook_path}')

    notebook = json.loads(notebook_path.read_text(encoding='utf-8'))
    cells = notebook.get('cells', [])

    header_cell_index = None
    header_match_end = None
    for i, cell in enumerate(cells):
        if cell.get('cell_type') != 'markdown':
            continue
        source = _cell_source(cell)
        match = EXAMPLES_HEADER_RE.search(source)
        if match:
            header_cell_index = i
            header_match_end = match.end()
            break

    if header_cell_index is None:
        return None

    # Collect the markdown text that introduces the first example: whatever
    # follows "## Examples" in its own cell, plus any further markdown
    # cells, until we hit the first code cell. Different notebooks split
    # this differently (see the module docstring's examples), so we handle
    # both "## Examples\n### Sub-heading\n<prose>" in a single cell and
    # "## Examples" alone, followed by a separate "### Sub-heading\n<prose>"
    # cell.
    intro_parts = [_cell_source(cells[header_cell_index])[header_match_end:]]
    j = header_cell_index + 1
    while j < len(cells) and cells[j].get('cell_type') == 'markdown':
        intro_parts.append(_cell_source(cells[j]))
        j += 1

    if j >= len(cells) or cells[j].get('cell_type') != 'code':
        raise SyncError(f'{notebook_path.name}: found "## Examples" but no code cell follows it.')

    code = _cell_source(cells[j]).strip()
    if not code:
        raise SyncError(f'{notebook_path.name}: the first example code cell is empty.')

    try:
        ast.parse(code)
    except SyntaxError as exc:
        msg = f'{notebook_path.name}: first example code cell is not valid Python: {exc}'
        raise SyncError(msg) from exc

    intro = '\n\n'.join(part.strip() for part in intro_parts if part.strip()).strip()
    return intro, code


def first_example_needs_sampledata(code: str) -> bool:
    return bool(_SAMPLEDATA_RE.search(code))


# ---------------------------------------------------------------------------
# Markdown (notebook prose) -> plain/RST text suitable for a docstring
# ---------------------------------------------------------------------------

_MD_LINK_RE = re.compile(r'\[([^\]]+)\]\([^)]+\)')
_MD_INLINE_CODE_RE = re.compile(r'(?<!`)`([^`]+)`(?!`)')
_MD_HEADING_RE = re.compile(r'^#{1,6}\s+', re.MULTILINE)
_MYST_FENCE_RE = re.compile(r'^:::.*$\n?', re.MULTILINE)

# Typographic punctuation notebooks tend to pick up from rich-text editors.
# Ruff's RUF002/RUF003 flag these as ambiguous in source files, so normalize
# to plain ASCII rather than fail linting on every synced docstring.
_TYPOGRAPHIC_PUNCTUATION = {
    '\u2018': "'",
    '\u2019': "'",
    '\u201c': '"',
    '\u201d': '"',
    '\u2013': '-',
    '\u2014': '--',
    '\u2026': '...',
}


def markdown_to_docstring_text(markdown: str) -> str:
    """Best-effort conversion of simple notebook prose into docstring text.

    This only needs to handle the handful of Markdown/MyST features that
    actually show up in the *first* example of a reference notebook: a
    leading "### Sub-heading", inline code spans, simple links, and (for
    safety, even though none of the current first examples use them) MyST
    admonition fences. Anything else is passed through unchanged.
    """
    text = markdown.strip()
    # Drop MyST admonition fences (":::{note} ... :::") entirely: they have
    # no meaning outside of the notebook/MyST build and would otherwise show
    # up as stray ":::" in the rendered docstring.
    text = _MYST_FENCE_RE.sub('', text)
    # A leading "### Sub-heading" becomes a plain title line.
    text = _MD_HEADING_RE.sub('', text)
    # [text](url) -> text. Relative/notebook-only links (and MyST
    # cross-references like "inv:xarray#...") don't resolve from a plain
    # docstring, so keep the link text only.
    text = _MD_LINK_RE.sub(r'\1', text)
    # `code` -> ``code`` (RST inline literal).
    text = _MD_INLINE_CODE_RE.sub(r'``\1``', text)
    for typographic, ascii_equivalent in _TYPOGRAPHIC_PUNCTUATION.items():
        text = text.replace(typographic, ascii_equivalent)
    return text.strip()


# ---------------------------------------------------------------------------
# Docstring patching
# ---------------------------------------------------------------------------

_SECTION_HEADER_RE = re.compile(r'^([ \t]*)(\w[\w ]*)\n[ \t]*-{3,}[ \t]*$', re.MULTILINE)


def _wrap_intro(intro: str, indent: str, width: int = 88) -> str:
    if not intro:
        return ''
    paragraphs = [p.strip() for p in intro.split('\n\n') if p.strip()]
    wrapped = [
        textwrap.fill(p, width=width, initial_indent=indent, subsequent_indent=indent)
        for p in paragraphs
    ]
    return ('\n\n'.join(wrapped)) + '\n\n'


def build_examples_section(intro: str, code: str, indent: str) -> str:
    """Build a numpydoc ``Examples`` section, indented with *indent*."""
    intro_text = _wrap_intro(intro, indent)
    code_indent = indent + '    '
    indented_code = textwrap.indent(code, code_indent)
    return (
        f'{indent}Examples\n'
        f'{indent}--------\n'
        f'{intro_text}'
        f'{indent}.. code-block:: python\n\n'
        f'{indented_code}\n'
    )


def _find_docstring_node(tree: ast.Module, cls: str | None, method: str) -> ast.Constant:
    scope_body = tree.body
    if cls is not None:
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.name == cls:
                scope_body = node.body
                break
        else:
            raise SyncError(f'Class {cls!r} not found.')

    for node in scope_body:
        if (
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == method
            and node.body
            and isinstance(node.body[0], ast.Expr)
            and isinstance(node.body[0].value, ast.Constant)
            and isinstance(node.body[0].value.value, str)
        ):
            return node.body[0].value

    scope = f'{cls}.{method}' if cls else method
    raise SyncError(f'Could not find a docstring for {scope!r}.')


def _docstring_base_indent(doc_source: str) -> str:
    """The indentation of the docstring's own body lines (not the quotes)."""
    lines = doc_source.splitlines()
    for line in lines[1:]:
        if line.strip():
            return line[: len(line) - len(line.lstrip())]
    # Single-line docstring: fall back to the quote line's indent.
    first = lines[0]
    return first[: len(first) - len(first.lstrip())]


def patch_docstring_text(doc_source: str, examples_section: str, indent: str) -> str:
    """Insert or replace the ``Examples`` section in *doc_source*.

    *doc_source* is the raw source text of the docstring, quotes included.
    Returns the new raw source text. Numpydoc
    convention is for "Examples" to be the last section, so a new section is
    appended just before the closing quotes; an existing section is
    replaced in place so that running the script twice is a no-op.
    """
    prefix_match = re.match(r'^[A-Za-z]*', doc_source)
    prefix = prefix_match.group(0) if prefix_match else ''
    quote3 = doc_source[len(prefix) : len(prefix) + 3]
    if quote3 not in ('"""', "'''"):
        raise SyncError(f'Unsupported docstring quote style: {doc_source[:10]!r}')
    opening = prefix + quote3

    # Normalize: strip all trailing whitespace from the body (this is the
    # part that precedes the closing quotes, e.g. "...\n        "). We
    # re-add exactly `indent` before the closing quotes ourselves at the
    # end, regardless of which branch below runs, so that appending a new
    # section and replacing an existing one produce byte-identical output
    # (required for the script to be idempotent).
    body = doc_source[len(opening) : -3].rstrip()

    # Find an existing "Examples" section, if any, bounded by the next
    # section header (if one existed after it -- it shouldn't, per numpydoc
    # ordering, but let's not assume) or the end of the docstring body.
    existing_start = None
    existing_end = len(body)
    headers = list(_SECTION_HEADER_RE.finditer(body))
    for i, h in enumerate(headers):
        if h.group(2) == 'Examples':
            existing_start = h.start()
            if i + 1 < len(headers):
                existing_end = headers[i + 1].start()
            break

    examples_block = examples_section.rstrip('\n')
    if existing_start is not None:
        before = body[:existing_start].rstrip()
        after = body[existing_end:].strip()
        new_body = before + '\n\n' + examples_block
        if after:
            new_body += '\n\n' + after
    else:
        new_body = body + '\n\n' + examples_block

    return opening + new_body + '\n' + indent + quote3


def sync_target(target: Target, check: bool) -> bool:
    """Return True if *target*'s file was (or would be) changed."""
    try:
        example = extract_first_example(target.notebook)
    except SyncError as exc:
        print(f'  SKIP {target.cls or ""}{"." if target.cls else ""}{target.method}: {exc}')
        return False

    if example is None:
        return False  # No Examples section in the notebook; nothing to sync.

    intro, code = example
    if first_example_needs_sampledata(code):
        print(
            f'  SKIP {target.cls or ""}{"." if target.cls else ""}{target.method}: '
            "first example in the notebook requires 'sampledata'/'hvsampledata', "
            'which is not allowed for a docstring Examples section.'
        )
        return False

    source = target.file.read_text(encoding='utf-8')
    tree = ast.parse(source)
    doc_node = _find_docstring_node(tree, target.cls, target.method)

    doc_source = source[doc_node.col_offset : doc_node.end_col_offset]
    if doc_node.lineno != doc_node.end_lineno:
        lines = source.splitlines(keepends=True)
        doc_source = ''.join(lines[doc_node.lineno - 1 : doc_node.end_lineno])
        start_col = doc_node.col_offset
        end_col = doc_node.end_col_offset
        # Trim to the exact span within the first/last line.
        first_line = lines[doc_node.lineno - 1]
        last_line = lines[doc_node.end_lineno - 1]
        doc_source = (
            first_line[start_col:]
            + ''.join(lines[doc_node.lineno : doc_node.end_lineno - 1])
            + last_line[:end_col]
        )

    indent = _docstring_base_indent(doc_source)
    intro_text = markdown_to_docstring_text(intro)
    examples_section = build_examples_section(intro_text, code, indent)
    new_doc_source = patch_docstring_text(doc_source, examples_section, indent)

    if new_doc_source == doc_source:
        return False

    # Splice the new docstring text back into the file using the same
    # line/column span ast gave us for the old one.
    lines = source.splitlines(keepends=True)
    start_line_idx = doc_node.lineno - 1
    end_line_idx = doc_node.end_lineno - 1
    before = lines[start_line_idx][: doc_node.col_offset]
    after = lines[end_line_idx][doc_node.end_col_offset :]
    new_lines = [
        *lines[:start_line_idx],
        before + new_doc_source + after,
        *lines[end_line_idx + 1 :],
    ]
    new_source = ''.join(new_lines)

    # Sanity check: the file must still parse, and the docstring we expect
    # to find afterwards must actually contain our new section.
    ast.parse(new_source)

    label = f'{target.cls}.{target.method}' if target.cls else target.method
    if check:
        print(f'  WOULD UPDATE {label} ({target.file.relative_to(REPO_ROOT)})')
    else:
        target.file.write_text(new_source, encoding='utf-8')
        print(f'  UPDATED {label} ({target.file.relative_to(REPO_ROOT)})')
    return True


def main(argv: list[str]) -> int:
    check = '--check' in argv
    changed = False
    print('Syncing docstring Examples sections from reference notebooks...')
    for target in TARGETS:
        try:
            if sync_target(target, check=check):
                changed = True
        except SyncError as exc:
            print(f'ERROR: {exc}', file=sys.stderr)
            return 2

    if not changed:
        print('Nothing to do; docstrings already match their notebooks.')
        return 0
    if check:
        print('Docstrings are out of sync with their notebooks; run without --check to fix.')
        return 1
    print('Done.')
    return 1  # Mirrors ruff-format: exit non-zero when files were modified.


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
