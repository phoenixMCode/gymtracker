import json
import math
import re
from urllib.parse import urlsplit

import httpx

from app.programs.baseline import RULES


def _ollama_json(base_url: str, endpoint: str, payload: dict, timeout: int) -> dict:
    parsed = urlsplit(base_url)
    if parsed.scheme not in {'http', 'https'} or not parsed.netloc or parsed.username or parsed.password:
        raise ValueError('Ollama URL must use HTTP or HTTPS without embedded credentials')
    response = httpx.post(
        f"{base_url.rstrip('/')}{endpoint}", json=payload, timeout=timeout,
    )
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict):
        raise ValueError('Ollama returned an invalid response')
    return data


def propose_json(base_url: str, model: str, context: dict) -> dict:
    payload = {
        "model": model,
        "stream": False,
        "format": "json",
        "prompt": (
            "Return one JSON object only with keys weight_delta, reps, rpe, reasoning. "
            "Use safe conservative values. Follow the athlete's programming rules: " + ' '.join(RULES) + " Context: "
            + json.dumps(context, sort_keys=True)
        ),
    }
    data = _ollama_json(base_url, '/api/generate', payload, timeout=30)
    response = data.get('response')
    if not isinstance(response, str):
        raise ValueError('Ollama returned no proposal')
    return validate_proposal(json.loads(response), context)


def validate_proposal(proposal: dict, context: dict) -> dict:
    allowed = {"weight_delta", "reps", "rpe", "reasoning"}
    if not isinstance(proposal, dict) or set(proposal) != allowed:
        raise ValueError("Ollama proposal has unexpected fields")
    weight_delta = proposal["weight_delta"]
    reps = proposal["reps"]
    rpe = proposal["rpe"]
    if isinstance(weight_delta,bool) or not isinstance(weight_delta, (int, float)) or not math.isfinite(weight_delta) or abs(weight_delta) > 10:
        raise ValueError("Excessive or invalid weight proposal")
    if isinstance(reps, bool) or not isinstance(reps, int) or not 1 <= reps <= 30:
        raise ValueError("Invalid rep proposal")
    if isinstance(rpe,bool) or not isinstance(rpe, (int, float)) or not math.isfinite(rpe) or not 1 <= rpe <= 10:
        raise ValueError("Invalid RPE proposal")
    if 'Explosive power' in context.get('exercise_classifications',[]) and rpe >= 10:
        raise ValueError('Olympic lift proposals must not target failure')
    if not isinstance(proposal["reasoning"], str):
        raise ValueError("Invalid reasoning")
    increment = context.get("load_increment", 2.5)
    if isinstance(increment, bool) or not isinstance(increment, (int, float)) or not math.isfinite(increment) or increment <= 0:
        raise ValueError('Invalid load increment')
    if abs(weight_delta) > 0:
        proposals = round(weight_delta / increment) * increment
        if proposals != weight_delta:
            raise ValueError("Weight proposal does not match the available increment")
    return proposal


def chat(base_url: str, model: str, question: str, workout_context: dict) -> str:
    prompt = (
        "You are responding to a coach chat. Answer only in plain English prose for the athlete. "
        "Never include SQL, database commands, JSON, code, code fences, table names, or implementation details. "
        "Follow these athlete-approved programming rules: " + ' '.join(RULES) + "\n"
        "Training context JSON: " + json.dumps(workout_context, sort_keys=True) + "\n"
        "Athlete question: " + question
    )
    payload = {
        "model": model,
        "stream": False,
        "think": False,
        "options": {"temperature": 0.2, "num_predict": 320, "num_ctx": 4096},
        "prompt": prompt,
    }
    data = _ollama_json(base_url, '/api/generate', payload, timeout=20)
    answer = data.get("response")
    if not isinstance(answer, str):
        raise ValueError("Ollama returned an invalid response")
    answer = answer.strip()
    if not answer:
        raise ValueError("Ollama returned an empty response")
    return plain_english_chat_response(answer)


def plain_english_chat_response(answer: str) -> str:
    text = answer.strip()
    if re.search(r"(?i)\b(select|insert|update|delete|create table|drop table|from\s+[\w]+|where\s+[\w]+)\b", text):
        raise ValueError("Ollama returned SQL instead of plain English")
    text = re.sub(r"```[^`]*```", "", text, flags=re.DOTALL)
    text = re.sub(r"(?s)\{[^{}]*\}", "", text)
    text = re.sub(r"\s+", " ", text).strip(" \n\t-*#")
    if not text:
        raise ValueError("Ollama returned no plain-English response")
    return text[:4000]
