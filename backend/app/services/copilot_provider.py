import json
from collections import deque
from threading import Lock
from time import monotonic
from typing import Literal

import httpx
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ANSWERS = {
    "uncertainty": "Model probabilities are uncalibrated scores. Use independent evidence to assess prediction uncertainty.",
    "confirmation": "The selected evidence cannot establish confirmed flooding, damage, casualties, or displacement.",
    "records": "The source cards show recorded values for the selected context. Missing measurements remain unavailable.",
    "unavailable": "Evidence is unavailable. Select an authorized record or research experiment to locate its recorded values.",
}
requests = deque()
request_lock = Lock()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FLOODVISION_COPILOT_", extra="ignore")
    mode: Literal["local", "fixture", "external"] = "local"
    api_key: SecretStr | None = None
    model: str | None = None


def topic(question, evidence):
    text = question.casefold()
    if any(word in text for word in ("damage", "casualties", "displacement", "confirmed flood")):
        return "confirmation"
    if any(word in text for word in ("confidence", "probability", "uncertainty")):
        return "uncertainty"
    matching = (
        (("forecast", "discharge", "acquisition catalog"), ("watch",)),
        (("receding", "temporal change"), ("temporal",)),
        (("exposure", "population intersection"), ("exposure",)),
        (("iou", "dice", "validation split", "test split"), ("test", "validation", "research")),
    )
    for words, domains in matching:
        if any(word in text for word in words):
            return "records" if any(any(part in item.title.casefold() for part in domains) for item in evidence) else "unavailable"
    return "records" if evidence else "unavailable"


def availability(settings):
    if settings.mode == "fixture":
        return "simulated_test"
    if settings.mode == "external":
        return "external_configured" if settings.api_key and settings.model else "external_unavailable"
    return "grounded_local"


def handle(settings, question, evidence):
    category = topic(question, evidence)
    mode = availability(settings)
    if mode != "external_configured":
        return ANSWERS[category], "simulated_test" if mode == "simulated_test" else "grounded_local"
    with request_lock:
        current = monotonic()
        while requests and current - requests[0] >= 3600:
            requests.popleft()
        if len(requests) >= 20:
            return ANSWERS[category], "grounded_local_fallback"
        requests.append(current)
    # The provider receives only an application-selected category. No user or record input leaves the API.
    payload = {"model": settings.model, "input": f"Return exactly this response category as plain text: {category}",
               "max_output_tokens": 32, "store": False}
    deadline = monotonic() + 5
    try:
        with httpx.Client(timeout=3, trust_env=False, follow_redirects=False) as client:
            with client.stream("POST", "https://api.openai.com/v1/responses", json=payload, headers={
                "Authorization": "Bearer " + settings.api_key.get_secret_value(),
            }) as response:
                response.raise_for_status()
                data = bytearray()
                for chunk in response.iter_bytes():
                    data.extend(chunk)
                    if len(data) > 32_768 or monotonic() > deadline:
                        return ANSWERS[category], "grounded_local_fallback"
        result = json.loads(data)
        values = [part["text"] for item in result["output"] if item.get("type") == "message"
                  for part in item.get("content", []) if part.get("type") == "output_text"]
        if len(values) == 1 and values[0].strip() == category:
            return ANSWERS[category], "external_category_validated"
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return ANSWERS[category], "grounded_local_fallback"
