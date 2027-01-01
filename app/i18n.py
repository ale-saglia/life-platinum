"""Public UI catalogs. Never change the process locale in a concurrent server."""

import json
from pathlib import Path
from typing import get_args

from app.schemas import Language

ROOT = Path(__file__).parent / "static" / "locales"
CATALOGS = {
    lang: json.loads((ROOT / f"{lang}.json").read_text(encoding="utf-8"))
    for lang in get_args(Language)
}
LANGUAGES = {lang: catalog["nativeName"] for lang, catalog in CATALOGS.items()}


def preferred(header: str) -> Language:
    best, quality = "en", 0
    for part in header.lower().split(","):
        tag, _, weight = part.strip().partition(";")
        code = tag.strip().split("-")[0]
        try:
            q = float(weight.strip().removeprefix("q=")) if weight else 1
        except ValueError:
            continue
        if code in CATALOGS and quality < q <= 1:
            best, quality = code, q
    return best


def language(request) -> Language:
    return getattr(request.state, "language", None) or preferred(
        request.headers.get("accept-language", "")
    )


def context(lang: Language | None):
    # The single public shell carries placeholders. Fill them on the device
    # before mounting any user content, including the contents of <template>.
    t = CATALOGS[lang] if lang else {key: f"[[{key}]]" for key in CATALOGS["en"]}
    return {
        "lang": lang or "en",
        "languages": LANGUAGES,
        "t": t,
        "day": lambda value: value.strftime("%d/%m/%Y" if lang == "it" else "%m/%d/%Y"),
        "number": lambda value: f"{value:,}".replace(",", "." if lang == "it" else ","),
    }
