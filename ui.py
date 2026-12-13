import json
from functools import lru_cache
from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates
from jinja2 import pass_context

ENGLISH_PATH = Path(__file__).with_name("ui_en.json")


@lru_cache(maxsize=1)
def load_english(path: Path, modified_ns: int):
    return json.loads(path.read_text(encoding="utf-8"))


def ui_context(request: Request):
    if request.cookies.get("ui_language") == "en":
        catalog = load_english(ENGLISH_PATH, ENGLISH_PATH.stat().st_mtime_ns)
        return {"language": "en", "english_ui": catalog}
    return {"language": "zh-Hant", "english_ui": {}}


@pass_context
def translate(context, message):
    return context["english_ui"].get(message, message)


templates = Jinja2Templates(directory="templates", context_processors=[ui_context])
templates.env.globals.update(t=translate)
