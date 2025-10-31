from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

import typer
from typer.models import OptionInfo
import yaml

try:
    from google import genai
except ImportError:  # pragma: no cover
    genai = None  # type: ignore

APP_ROOT = Path(__file__).resolve().parents[2]
DATA_PATH = APP_ROOT / "data" / "personas.yaml"
PROMPT_DIR = APP_ROOT / "prompts"
HEADSHOT_OUTPUT_DIR = APP_ROOT / "data" / "headshots"
HEADSHOT_PLACEHOLDER = "HEADSHOT_URL"
DEFAULT_TEXT_MODEL = os.getenv("GOOGLE_GENAI_MODEL", "gemini-2.5-flash")
DEFAULT_IMAGE_MODEL = os.getenv("GOOGLE_GENAI_IMAGE_MODEL", "gemini-2.5-flash-image")


def persona_id_option() -> OptionInfo:
    return typer.Option(
        None,
        "--persona-id",
        "-p",
        help="Persona id(s) to include. Defaults to all.",
    )


def limit_option() -> OptionInfo:
    return typer.Option(None, "--limit", "-l", help="Limit number of personas processed.")


def api_key_option() -> OptionInfo:
    return typer.Option(None, "--api-key", help="API key (overrides env var).")


def load_personas() -> dict[str, dict]:
    if not DATA_PATH.exists():
        raise FileNotFoundError(f"Persona data not found at {DATA_PATH}")
    with DATA_PATH.open("r", encoding="utf-8") as fh:
        payload = yaml.safe_load(fh)
    personas = payload.get("personas", [])
    return {persona["id"]: persona for persona in personas}


def load_template(path: Path) -> str:
    if not path.exists():
        raise FileNotFoundError(f"Prompt template missing at {path}")
    return path.read_text(encoding="utf-8")


def persona_json(persona: dict) -> str:
    persona_payload = json.loads(json.dumps(persona))
    persona_payload.setdefault("headshot_url", persona_payload.get("headshot_url", HEADSHOT_PLACEHOLDER))
    return json.dumps(persona_payload, ensure_ascii=False, indent=2)


def render_prompt(template_path: Path, persona: dict) -> str:
    template = load_template(template_path)
    rendered = template.replace("{{persona_json}}", persona_json(persona))
    return rendered.strip()


def yield_personas(
    personas: dict[str, dict],
    ids: Optional[List[str]],
    limit: Optional[int],
) -> Iterable[dict]:
    selected_ids: Iterable[str]
    if ids:
        missing = [pid for pid in ids if pid not in personas]
        if missing:
            raise typer.BadParameter(f"Unknown persona ids: {', '.join(missing)}")
        selected_ids = ids
    else:
        selected_ids = personas.keys()

    count = 0
    for pid in selected_ids:
        yield personas[pid]
        count += 1
        if limit and count >= limit:
            break


def get_client(api_key: Optional[str]) -> "genai.Client":
    if genai is None:
        raise RuntimeError("google-genai is not installed. Run `mise run install-deps` first.")
    key = api_key or os.getenv("GOOGLE_GENAI_API_KEY")
    if not key:
        raise typer.BadParameter("API key is required via --api-key or GOOGLE_GENAI_API_KEY.")
    return genai.Client(api_key=key)


def update_persona_fields(persona_id: str, **fields: object) -> bool:
    if not fields:
        return False

    if not DATA_PATH.exists():
        raise FileNotFoundError(f"Persona data not found at {DATA_PATH}")

    with DATA_PATH.open("r", encoding="utf-8") as fh:
        payload = yaml.safe_load(fh) or {}

    personas = payload.get("personas")
    if not isinstance(personas, list):
        raise ValueError("Expected `personas` list in personas.yaml.")

    updated = False
    for persona in personas:
        if persona.get("id") == persona_id:
            for key, value in fields.items():
                persona[key] = value
            updated = True
            break

    if updated:
        with DATA_PATH.open("w", encoding="utf-8") as fh:
            yaml.safe_dump(payload, fh, sort_keys=False, allow_unicode=True)

    return updated


def invoke_text_model(
    client: "genai.Client",
    model: str,
    prompt: str,
    *,
    response_mime_type: Optional[str] = None,
    response_schema: Optional[Any] = None,
) -> str:
    request_kwargs: Dict[str, object] = {"model": model, "contents": prompt}
    config: Dict[str, object] = {}
    if response_mime_type:
        config["response_mime_type"] = response_mime_type
    if response_schema:
        config["response_schema"] = response_schema
    if config:
        request_kwargs["config"] = config

    response = client.models.generate_content(**request_kwargs)
    if hasattr(response, "text") and response.text:
        return response.text
    if hasattr(response, "candidates") and response.candidates:
        texts = []
        for candidate in response.candidates:
            content = getattr(candidate, "content", None)
            if content and getattr(content, "parts", None):
                for part in content.parts:
                    text = getattr(part, "text", None)
                    if text:
                        texts.append(text)
        if texts:
            return "\n".join(texts)
    raise RuntimeError("Could not extract text from model response.")
