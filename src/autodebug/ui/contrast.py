"""Vérification des contrastes WCAG à partir des jetons de ``static/css/app.css``.

Les couleurs sont lues dans la feuille de style elle-même (pas de copie à tenir à jour). Les
couleurs translucides (``rgb(r g b / a%)``) sont composées sur le fond où elles sont posées.
"""

from __future__ import annotations

import re
from pathlib import Path

CSS = Path(__file__).resolve().parent / "static" / "css" / "app.css"
AA_TEXT = 4.5
AA_LARGE = 3.0  # texte ≥ 18,66 px gras, icônes et composants (WCAG 1.4.11)

RGB = tuple[float, float, float]

# (premier plan, fond, posé sur, seuil, usage)
PAIRS: list[tuple[str, str, str | None, float, str]] = [
    ("--text", "--bg", None, AA_TEXT, "Texte sur le fond"),
    ("--text", "--surface", None, AA_TEXT, "Texte sur une carte"),
    ("--text-2", "--bg", None, AA_TEXT, "Texte secondaire sur le fond"),
    ("--text-2", "--surface", None, AA_TEXT, "Texte secondaire sur une carte"),
    ("--text-2", "--surface-2", None, AA_TEXT, "En-tête de tableau"),
    ("--accent-text", "--surface", None, AA_TEXT, "Lien / accent sur une carte"),
    ("--accent-text", "--bg", None, AA_TEXT, "Lien / accent sur le fond"),
    ("--on-accent", "--accent", None, AA_TEXT, "Texte du bouton principal"),
    ("--ok", "--ok-soft", "--surface", AA_TEXT, "Badge « Réussi »"),
    ("--fail", "--fail-soft", "--surface", AA_TEXT, "Badge « Échec »"),
    ("--accent-text", "--accent-soft", "--surface", AA_TEXT, "Badge « En cours »"),
    ("--text-2", "--wait-soft", "--surface", AA_TEXT, "Badge « En attente »"),
    ("--fail", "--surface", None, AA_TEXT, "Bouton « Arrêter » (contour)"),
    ("--on-danger", "--fail", None, AA_TEXT, "Bouton danger plein (« Arrêter le PID »)"),
    ("--warn", "--surface", None, AA_TEXT, "Jauge au-delà du seuil (texte)"),
    ("--bg", "--text", None, AA_TEXT, "Infobulle et notification"),
    ("--code-kw", "--bg", None, AA_TEXT, "Code : mot-clé"),
    ("--code-str", "--bg", None, AA_TEXT, "Code : chaîne"),
    ("--code-num", "--bg", None, AA_TEXT, "Code : nombre"),
    ("--code-com", "--bg", None, AA_TEXT, "Code : commentaire"),
    ("--text", "--diff-add", "--surface", AA_TEXT, "Diff : ligne ajoutée"),
    ("--text", "--diff-del", "--surface", AA_TEXT, "Diff : ligne retirée"),
    ("--ok", "--diff-add", "--surface", AA_LARGE, "Diff : symbole plus"),
    ("--fail", "--diff-del", "--surface", AA_LARGE, "Diff : symbole moins"),
    ("--on-accent", "--accent", None, AA_TEXT, "Badge « Retenu »"),
    ("--accent", "--surface", None, AA_LARGE, "Accent graphique (focus, jauge)"),
    ("--field-border", "--surface", None, AA_LARGE, "Contour des champs de saisie"),
    ("--field-border", "--bg", None, AA_LARGE, "Contour des champs (sur le fond)"),
]


def _block(css: str, selector_regex: str) -> str:
    m = re.search(selector_regex + r"\s*\{(.*?)\n\}", css, re.S)
    return m.group(1) if m else ""


def _vars(block: str) -> dict[str, str]:
    return {k: v.strip() for k, v in re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", block)}


def themes(css_path: Path = CSS) -> dict[str, dict[str, str]]:
    css = css_path.read_text(encoding="utf-8")
    dark = _vars(_block(css, r"(?m)^:root"))
    light = {**dark, **_vars(_block(css, r':root\[data-theme="light"\]'))}
    return {"sombre": dark, "clair": light}


def _resolve(name: str, tokens: dict[str, str], depth: int = 0) -> str:
    value = tokens[name]
    m = re.fullmatch(r"var\((--[\w-]+)\)", value)
    if m and depth < 5:
        return _resolve(m.group(1), tokens, depth + 1)
    return value


def parse(value: str) -> tuple[RGB, float]:
    value = value.strip()
    if value.startswith("#"):
        h = value[1:]
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)), 1.0
    m = re.fullmatch(
        r"rgba?\(\s*([\d.]+)[ ,]+([\d.]+)[ ,]+([\d.]+)\s*(?:[/,]\s*([\d.]+)(%?))?\s*\)", value
    )
    if not m:
        raise ValueError(f"couleur non reconnue : {value}")
    alpha = 1.0
    if m.group(4):
        alpha = float(m.group(4)) / (100 if m.group(5) else 1)
    return (float(m.group(1)), float(m.group(2)), float(m.group(3))), alpha


def blend(fg: tuple[RGB, float], bg: RGB) -> RGB:
    (r, g, b), a = fg
    return (r * a + bg[0] * (1 - a), g * a + bg[1] * (1 - a), b * a + bg[2] * (1 - a))


def luminance(rgb: RGB) -> float:
    def ch(c: float) -> float:
        c /= 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (ch(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ratio(a: RGB, b: RGB) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def report(css_path: Path = CSS) -> list[dict]:
    rows = []
    for theme, tokens in themes(css_path).items():
        for fg, bg, base, threshold, usage in PAIRS:
            base_rgb = parse(_resolve(base, tokens))[0] if base else None
            bg_c = parse(_resolve(bg, tokens))
            bg_rgb = blend(bg_c, base_rgb) if base_rgb else bg_c[0]
            fg_rgb = blend(parse(_resolve(fg, tokens)), bg_rgb)
            r = ratio(fg_rgb, bg_rgb)
            rows.append(
                {
                    "theme": theme,
                    "usage": usage,
                    "fg": fg,
                    "bg": bg if not base else f"{bg} sur {base}",
                    "ratio": round(r, 2),
                    "seuil": threshold,
                    "ok": r >= threshold,
                }
            )
    return rows


if __name__ == "__main__":
    for row in report():
        mark = "OK " if row["ok"] else "NON"
        print(f"{mark} {row['theme']:6s} {row['ratio']:5.2f} (>= {row['seuil']}) {row['usage']}")
