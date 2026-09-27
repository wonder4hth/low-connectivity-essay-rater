import json

import httpx
import ollama

MODEL_NAME = "llama3.2:3b"
SEED = 42  # fixed for reproducibility

# Separate connect vs. read timeout: fail fast (a few seconds) if Ollama isn't
# reachable at all, but allow generation itself to take a while on CPU.
_TIMEOUT = httpx.Timeout(connect=5.0, read=420.0, write=10.0, pool=5.0)
_client = ollama.Client(timeout=_TIMEOUT)


class ModelUnavailableError(RuntimeError):
    pass


def call_model(system_prompt: str, user_content: str, seed_offset: int = 0) -> dict:
    """`seed_offset` lets a caller retry with a different (still fixed, still
    reproducible) seed. With a *fixed* seed, retrying after a bad generation
    would otherwise resend the identical request and get the identical broken
    output back every time -- offsetting the seed is what makes a retry able to
    actually produce something different."""
    try:
        response = _client.chat(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
            format="json",
            options={"seed": SEED + seed_offset},
        )
    except httpx.ConnectError as e:
        raise ModelUnavailableError(
            f"Could not reach the local Ollama server to run '{MODEL_NAME}'. "
            f"Make sure Ollama is running (`ollama serve`) and the model is "
            f"pulled (`ollama pull {MODEL_NAME}`)."
        ) from e
    except httpx.TimeoutException as e:
        # The server responded (or is at least reachable) but generation didn't
        # finish within the read timeout -- this is "slow/overloaded", a
        # different situation from "not running", and worth telling apart.
        raise ModelUnavailableError(
            f"The local Ollama server is reachable but '{MODEL_NAME}' didn't "
            f"finish generating within {_TIMEOUT.read:.0f}s. The machine may be "
            f"under heavy load (e.g. another generation already running) -- "
            f"try again once it's free, or on a less loaded machine."
        ) from e

    content = response["message"]["content"]
    try:
        return json.loads(content)
    except json.JSONDecodeError as e:
        raise ValueError(
            f"Model did not return valid JSON: {e}\nRaw output:\n{content}"
        ) from e
