"""Markdown for a static shields.io badge that states a judge's measured kappa."""

from urllib.parse import quote


def kappa_color(kappa):
    if kappa is None:
        return "lightgrey"
    if kappa >= 0.8:
        return "brightgreen"
    if kappa >= 0.6:
        return "green"
    if kappa >= 0.4:
        return "yellow"
    return "red"


def _seg(text):
    # shields.io static badges: '-' must be doubled, '_' means a space, so we encode explicitly.
    return quote(text.replace("-", "--").replace(" ", "_"), safe="_()=.")


def badge_markdown(kappa, n, *, label="judge kappa"):
    message = "n/a" if kappa is None else f"{kappa:.2f} (n={n})"
    url = f"https://img.shields.io/badge/{_seg(label)}-{_seg(message)}-{kappa_color(kappa)}"
    return f"![{label}]({url})"
