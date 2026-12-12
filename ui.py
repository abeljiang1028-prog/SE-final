import json
from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates
from jinja2 import pass_context

ENGLISH = json.loads(Path(__file__).with_name("ui_en.json").read_text(encoding="utf-8"))


def ui_context(request: Request):
    return {"language": "en" if request.cookies.get("ui_language") == "en" else "zh-Hant"}


@pass_context
def translate(context, message):
    return ENGLISH.get(message, message) if context["language"] == "en" else message


templates = Jinja2Templates(directory="templates", context_processors=[ui_context])
templates.env.globals.update(t=translate, english_ui=ENGLISH)
