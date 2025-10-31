from __future__ import annotations

import base64
import binascii
from collections.abc import Sequence as SequenceCollection
from pathlib import Path
from typing import Iterable, List, Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax

from scripts.core import shared


console = Console()

HEADSHOT_PROMPT_PATH = shared.PROMPT_DIR / "headshot_prompt.txt"
DEFAULT_TEXT_MODEL = shared.DEFAULT_TEXT_MODEL
DEFAULT_IMAGE_MODEL = shared.DEFAULT_IMAGE_MODEL


def _decode_raw_image(raw: object, mime_type: Optional[str], default_mime: str) -> Optional[tuple[bytes, str]]:
    if raw is None:
        return None
    mime = mime_type or default_mime
    if isinstance(raw, bytes):
        return raw, mime
    if isinstance(raw, str):
        try:
            return base64.b64decode(raw), mime
        except binascii.Error:
            return None
    return None


def _ensure_iterable(value: object) -> Iterable[object]:
    if value is None:
        return ()
    if isinstance(value, (list, tuple, set)):
        return value
    if isinstance(value, SequenceCollection) and not isinstance(value, (str, bytes, bytearray)):
        return value
    return (value,)


def _extract_payload_from_obj(
    source: object,
    default_mime: str,
    fallback_mime: Optional[str] = None,
) -> Optional[tuple[bytes, str]]:
    if source is None:
        return None
    mime_hint = getattr(source, "mime_type", None) or fallback_mime or default_mime
    for attr in ("image_bytes", "bytes", "data", "b64_json"):
        raw = getattr(source, attr, None)
        decoded = _decode_raw_image(raw, mime_hint, default_mime)
        if decoded:
            return decoded
    return None


def _extract_from_container(container: object, default_mime: str) -> Optional[tuple[bytes, str]]:
    payload = _extract_payload_from_obj(container, default_mime)
    if payload:
        return payload
    nested = getattr(container, "image", None)
    if nested is not None:
        return _extract_payload_from_obj(nested, default_mime, getattr(container, "mime_type", None))
    return None


def extract_image_bytes(response: object) -> tuple[bytes, str]:
    default_mime = "image/png"

    for attr in ("images", "generated_images"):
        containers = getattr(response, attr, None)
        for container in _ensure_iterable(containers):
            payload = _extract_from_container(container, default_mime)
            if payload:
                return payload

    candidates = getattr(response, "candidates", None) or []
    for candidate in candidates:
        content = getattr(candidate, "content", None)
        parts = getattr(content, "parts", None)
        for part in _ensure_iterable(parts):
            inline = getattr(part, "inline_data", None)
            payload = _extract_payload_from_obj(inline, default_mime)
            if payload:
                return payload

    raise RuntimeError("No image bytes found in headshot response.")


def describe_response(response: object) -> str:
    lines = [f"type={type(response)}"]
    candidates = getattr(response, "candidates", None) or []
    if not candidates:
        lines.append("No candidates present in response.")
    for idx, candidate in enumerate(candidates):
        finish_reason = getattr(candidate, "finish_reason", None)
        safety = getattr(candidate, "safety_ratings", None)
        lines.append(f"Candidate {idx}: finish_reason={finish_reason}, safety={safety}")
        content = getattr(candidate, "content", None)
        parts = getattr(content, "parts", None) if content else None
        if not parts:
            lines.append("  No parts in content.")
            continue
        for p_idx, part in enumerate(parts):
            text = getattr(part, "text", None)
            inline = getattr(part, "inline_data", None)
            summary = ""
            if text:
                summary = f"text preview={text[:200]!r}"
            elif inline and getattr(inline, "data", None):
                data = getattr(inline, "data")
                summary = f"inline_data bytes={len(data)} mime={getattr(inline, 'mime_type', None)}"
            else:
                summary = f"part type={type(part)}"
            lines.append(f"  Part {p_idx}: {summary}")
    return "\n".join(lines)


def generate_headshot_image(
    client: "shared.genai.Client",
    model: str,
    image_prompt: str,
    persona_id: str,
    output_dir: Path,
    debug: bool = False,
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    image_prompt = (image_prompt or "").strip()
    if not image_prompt:
        raise RuntimeError("Image prompt cannot be empty.")
    try:
        response = client.models.generate_content(model=model, contents=[image_prompt])
        if debug:
            console.print(Panel(describe_response(response), title="Headshot Raw Response", style="yellow"))
        image_bytes, mime_type = extract_image_bytes(response)
    except Exception as exc:  # pragma: no cover
        if "response" in locals():
            console.print(Panel(describe_response(response), title="Headshot Raw Response (error)", style="red"))
        raise RuntimeError(
            "Unable to generate headshot image using generate_content with model "
            f"{model}. {exc}. "
            "Run with --debug to inspect the raw response, retry with a short backoff, "
            "or override the model via --image-model/GOOGLE_GENAI_IMAGE_MODEL if the current one lacks quota."
        )

    return _persist_headshot(image_bytes, mime_type, persona_id, output_dir)


def _persist_headshot(image_bytes: bytes, mime_type: str, persona_id: str, output_dir: Path) -> Path:
    extension = ".png"
    if mime_type == "image/jpeg":
        extension = ".jpg"
    elif mime_type == "image/webp":
        extension = ".webp"

    output_path = output_dir / f"{persona_id}{extension}"
    output_path.write_bytes(image_bytes)
    return output_path


def generate_headshots(
    persona_id: Optional[List[str]],
    limit: Optional[int],
    text_model: str,
    image_model: str,
    api_key: Optional[str],
    dry_run: bool,
    headshot_dir: Path,
    skip_existing: bool,
    update_personas: bool,
    debug: bool,
) -> None:
    personas = shared.load_personas()
    client = shared.get_client(api_key) if not dry_run else None

    for persona in shared.yield_personas(personas, persona_id, limit):
        console.rule(f"[bold cyan]{persona['id']} - {persona['full_name']}")
        template_text = shared.render_prompt(HEADSHOT_PROMPT_PATH, persona)
        console.print(
            Panel(
                Syntax(template_text, "text", theme="monokai", line_numbers=False),
                title="Headshot Prompt Template",
            )
        )

        persona_headshot = persona.get("headshot_url")
        existing_path: Optional[Path] = None
        if persona_headshot and persona_headshot != shared.HEADSHOT_PLACEHOLDER:
            existing_path = Path(persona_headshot)
            if not existing_path.is_absolute():
                existing_path = shared.APP_ROOT / existing_path

        if skip_existing and existing_path and existing_path.exists():
            console.print(f"[yellow]Headshot already exists at {existing_path}; skipping generation.[/yellow]")
            continue

        if dry_run:
            console.print("[yellow]Dry-run enabled; skipping headshot prompt + image generation.[/yellow]")
            continue

        if client is None:
            console.print("[bold red]Client not initialised; cannot generate headshots.[/bold red]")
            continue

        image_prompt = shared.invoke_text_model(client, text_model, template_text).strip()
        if not image_prompt:
            console.print("[bold red]Headshot prompt generation returned empty output; skipping image call.[/bold red]")
            continue

        if debug:
            console.print(
                Panel(
                    Syntax(image_prompt, "text", theme="monokai", line_numbers=False),
                    title="Headshot Prompt (LLM Output)",
                )
            )

        try:
            output_path = generate_headshot_image(
                client=client,
                model=image_model,
                image_prompt=image_prompt,
                persona_id=persona["id"],
                output_dir=headshot_dir,
                debug=debug,
            )
        except RuntimeError as exc:
            console.print(f"[bold red]Headshot generation failed:[/bold red] {exc}")
        else:
            console.print(f"[bold green]Saved headshot image to {output_path}[/bold green]")
            if update_personas:
                try:
                    relative_path = output_path.relative_to(shared.APP_ROOT)
                except ValueError:
                    relative_path = output_path
                headshot_value = relative_path.as_posix()
                if shared.update_persona_fields(persona["id"], headshot_url=headshot_value):
                    console.print(
                        f"[bold green]Updated personas.yaml with headshot for {persona['id']} ({headshot_value}).[/bold green]"
                    )
                else:
                    console.print(
                        f"[bold red]Failed to update personas.yaml for {persona['id']}; entry not found.[/bold red]"
                    )
