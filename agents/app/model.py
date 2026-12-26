"""Talks to the small AI model on this computer (Ollama). No code leaves it."""

import json
import re
from collections.abc import Callable
from urllib.request import Request, urlopen

URL = "http://127.0.0.1:11434/api/chat"
MODEL = "qwen3.5:2b"
WAIT = 240  # seconds. Loading the model takes most of a minute on a small laptop.
MAX_WORDS_OUT = 220  # really tokens: small pieces of words

Ask = Callable[[list[dict], dict], dict]


def ask(messages: list[dict], shape: dict) -> dict:
    body = {
        "model": MODEL,
        "messages": messages,
        "format": shape,
        "stream": False,
        "think": False,  # with thinking on, this small model can go on for minutes
        "keep_alive": "10m",
        "options": {"temperature": 0, "num_predict": MAX_WORDS_OUT, "num_ctx": 2048},
    }
    headers = {"Content-Type": "application/json"}
    request = Request(URL, json.dumps(body).encode(), headers)
    with urlopen(request, timeout=WAIT) as response:
        return json.load(response)


def read_answer(answer: dict) -> dict:
    if answer.get("done_reason") == "length":
        raise ValueError("the answer was too long")
    return json.loads(answer["message"]["content"])


def check_text(text: str, given: str) -> str:
    """Raises ValueError when the text says something that is not in the facts."""
    if not 20 <= len(text) <= 800:
        raise ValueError("the answer was too short or too long")
    if "http" in text.lower():
        raise ValueError("the answer contains a link")
    for claim in re.findall(r"CVE-\d+-\d+|\d+(?:\.\d+)+", text, re.IGNORECASE):
        if claim.upper() not in given.upper():
            raise ValueError(f"the answer mentions {claim}, which is not in the facts")
    return text


def unload() -> None:
    """Frees about 2 GB of memory, which the next step needs."""
    body = {"model": MODEL, "messages": [], "keep_alive": 0}
    headers = {"Content-Type": "application/json"}
    request = Request(URL, json.dumps(body).encode(), headers)
    try:
        with urlopen(request, timeout=10):
            pass
    except OSError:
        pass  # Ollama is not running, so there is nothing to free
