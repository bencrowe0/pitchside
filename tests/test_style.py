"""The look's tokens live in pitchside/style.py only: a module that defines one of their values again drifts the
moment the token changes (phase 2, 17 Nov: the team colours were defined in three modules)."""
import ast
from pathlib import Path

from pitchside import style

SRC = Path(style.__file__).resolve().parent


def _token_values() -> dict[str, str]:
    return {v: k for k, v in vars(style).items() if k.isupper() and isinstance(v, str)}


def _constants(tree: ast.Module):
    """Module-level `NAME = "..."` and `A, B = "...", "..."` string constants."""
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            names = target.elts if isinstance(target, ast.Tuple) else [target]
            values = node.value.elts if isinstance(node.value, ast.Tuple) else [node.value]
            for n, v in zip(names, values):
                if isinstance(n, ast.Name) and isinstance(v, ast.Constant) and isinstance(v.value, str):
                    yield n.id, v.value, node.lineno


def test_no_module_redefines_a_style_token():
    tokens = _token_values()
    found = []
    for f in sorted(SRC.rglob("*.py")):
        if f.name == "style.py":
            continue
        for name, value, line in _constants(ast.parse(f.read_text(encoding="utf-8"))):
            if value in tokens:
                found.append(f"{f.relative_to(SRC)}:{line} {name} = {value!r}: import style.{tokens[value]}")
    assert not found, found


def test_modules_use_the_style_values():
    from pitchside.app import pitch, theme
    from pitchside.football import report_fig
    assert (theme.BG, theme.LINE, theme.FONT) == (style.BG, style.BORDER, style.FONT)
    assert (pitch.HOME, pitch.AWAY, pitch.LINE, pitch.GRASS, pitch.FONT) == (
        style.HOME, style.AWAY, style.PITCH_LINE, style.GRASS, style.FONT_STACK)
    assert (report_fig.HOME, report_fig.AWAY, report_fig.LINE) == (style.HOME, style.AWAY, style.FIG_LINE)


def test_player_style_has_every_key_the_player_needs():
    from pitchside.player import STYLE_KEYS
    assert set(style.player_style()) == set(STYLE_KEYS)
