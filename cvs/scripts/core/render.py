from __future__ import annotations

import json
import random
from datetime import datetime
from pathlib import Path
from typing import List, Optional

import typer
from jinja2 import Environment, FileSystemLoader, select_autoescape
from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax
from weasyprint import HTML
from pydantic import ValidationError

from scripts.core import schema, shared


console = Console()

CV_PROMPT_PATH = shared.PROMPT_DIR / "cv_structured_prompt.txt"
TEMPLATE_FILES = [
    "layout_modern.html.j2",
    "layout_classic.html.j2",
    "layout_creative.html.j2",
    "layout_compact.html.j2",
]

CV_RESPONSE_SCHEMA = schema.CVPayload
DEFAULT_TEMPLATE_STRATEGY = "cycle"


def format_range(start: Optional[str], end: Optional[str]) -> str:
    def fmt(value: Optional[str]) -> str:
        if not value:
            return ""
        lower = value.lower()
        if lower in {"present", "current"}:
            return "Present"
        for fmt_str in ("%Y-%m", "%Y/%m", "%b %Y", "%Y"):
            try:
                dt = datetime.strptime(value, fmt_str)
            except ValueError:
                continue
            if fmt_str == "%Y":
                return dt.strftime("%Y")
            return dt.strftime("%b %Y")
        return value

    start_fmt = fmt(start)
    end_fmt = fmt(end)

    if start_fmt and end_fmt:
        return f"{start_fmt} – {end_fmt}"
    if start_fmt:
        return start_fmt
    if end_fmt:
        return end_fmt
    return ""


def strip_code_fences(output: str) -> str:
    text = output.strip()
    if text.startswith("```"):
        text = text[3:]
        if "\n" in text:
            first_line, rest = text.split("\n", 1)
            if first_line.strip().lower() in {"json", "yaml", "json5"}:
                text = rest
            else:
                text = first_line + "\n" + rest
        if text.endswith("```"):
            text = text[:-3]
        elif "```" in text:
            text = text.rsplit("```", 1)[0]
    if text.lower().startswith("json\n"):
        text = text.split("\n", 1)[1]
    return text.strip()


def load_cv_payload(text: str) -> dict:
    try:
        return json.loads(text)
    except json.JSONDecodeError as original_exc:
        cleaned = strip_code_fences(text)
        if cleaned == text:
            raise ValueError(f"Unable to parse CV JSON: {original_exc}\nText:\n{text[:500]}") from original_exc
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError as exc:  # pragma: no cover - depends on model response
            raise ValueError(f"Unable to parse CV JSON: {exc}\nText:\n{cleaned[:500]}") from exc


def parse_cv_payload(text: str) -> dict:
    raw_payload = load_cv_payload(text)
    try:
        payload_obj = CV_RESPONSE_SCHEMA.model_validate(raw_payload)
    except ValidationError as exc:
        raise ValueError("CV payload does not match expected schema.") from exc

    data = payload_obj.model_dump(mode="python", exclude_none=True)

    skills_obj = payload_obj.skills or schema.CVSkills()
    data["skills"] = {
        "core": skills_obj.core or [],
        "technical": skills_obj.technical or [],
        "tools": skills_obj.tools or [],
        "soft": skills_obj.soft or [],
        "languages": skills_obj.languages or [],
    }

    for key in ("experience", "education", "certifications", "projects", "volunteer", "interests"):
        value = data.get(key)
        if isinstance(value, list):
            continue
        data[key] = []

    return data


def choose_template(idx: int, strategy: str, specified: Optional[str]) -> str:
    if specified:
        if specified not in TEMPLATE_FILES:
            raise typer.BadParameter(
                f"Template '{specified}' not found. Available: {', '.join(TEMPLATE_FILES)}"
            )
        return specified
    if strategy == "random":
        return random.choice(TEMPLATE_FILES)
    return TEMPLATE_FILES[idx % len(TEMPLATE_FILES)]


def resolve_headshot(persona: dict) -> Optional[Path]:
    headshot = persona.get("headshot_url")
    if not headshot or headshot == shared.HEADSHOT_PLACEHOLDER:
        return None
    path = Path(headshot)
    absolute = path if path.is_absolute() else shared.APP_ROOT / path
    if not absolute.exists():
        return None
    try:
        relative = absolute.relative_to(shared.APP_ROOT)
    except ValueError:
        return absolute
    return relative


def build_environment(templates_dir: Path) -> Environment:
    env = Environment(
        loader=FileSystemLoader(str(templates_dir)),
        autoescape=select_autoescape(enabled_extensions=("html", "j2"), default=False),
    )
    env.globals["format_range"] = format_range
    return env


def prepare_output_dirs(output_dir: Path, store_json: bool) -> Optional[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    if not store_json:
        return None
    json_dir = output_dir / "json"
    json_dir.mkdir(parents=True, exist_ok=True)
    return json_dir


def resolve_json_input_dir(json_input_dir: Optional[Path]) -> Optional[Path]:
    if not json_input_dir:
        return None
    resolved = json_input_dir.resolve()
    if not resolved.exists():
        raise typer.BadParameter(f"JSON input directory {resolved} does not exist.")
    return resolved


def display_prompt(prompt_text: str, using_disk_json: bool) -> None:
    if using_disk_json:
        console.print("[cyan]Using existing JSON from disk (skipping LLM call).[/cyan]")
        return
    console.print(Panel(Syntax(prompt_text, "markdown", theme="monokai", line_numbers=False), title="CV Prompt"))


def load_json_output(
    persona: dict,
    json_input_dir: Optional[Path],
    prompt_text: str,
    client: Optional["shared.genai.Client"],
    text_model: str,
    debug: bool,
) -> str:
    if json_input_dir:
        json_path = json_input_dir / f"{persona['id']}.json"
        if not json_path.exists():
            raise FileNotFoundError(f"JSON file not found for persona {persona['id']} in {json_input_dir}")
        return json_path.read_text(encoding="utf-8")

    if client is None:
        raise RuntimeError("Client must be initialised when json_input_dir is not provided.")

    json_output = shared.invoke_text_model(
        client,
        text_model,
        prompt_text,
        response_mime_type="application/json",
        response_schema=CV_RESPONSE_SCHEMA,
    )
    if debug:
        console.print(Panel(Syntax(json_output, "json", theme="monokai", line_numbers=False), title="Model Output"))
    return json_output


def store_json_payload(json_dir: Optional[Path], persona_id: str, cv_payload: dict) -> None:
    if not json_dir:
        return
    (json_dir / f"{persona_id}.json").write_text(json.dumps(cv_payload, indent=2, ensure_ascii=False))


def build_render_context(persona: dict, cv_payload: dict) -> dict:
    profile = cv_payload.setdefault("profile", {})
    profile.setdefault("full_name", persona.get("full_name"))
    profile.setdefault("headline", persona.get("headline"))

    persona_location = persona.get("location") or {}
    profile_location = profile.setdefault("location", {})
    profile_location.setdefault("city", persona_location.get("city"))
    profile_location.setdefault("country", persona_location.get("country"))

    persona_contact = persona.get("contact") or {}
    profile_contact = profile.setdefault("contact", {})
    for field in ("email", "phone", "linkedin", "website"):
        if not profile_contact.get(field):
            profile_contact[field] = persona_contact.get(field)

    headshot_path = resolve_headshot(persona)
    return {
        "profile": profile,
        "summary": cv_payload.get("summary", ""),
        "experience": cv_payload.get("experience", []),
        "education": cv_payload.get("education", []),
        "certifications": cv_payload.get("certifications", []),
        "skills": cv_payload.get("skills", {}),
        "projects": cv_payload.get("projects", []),
        "volunteer": cv_payload.get("volunteer", cv_payload.get("volunteering", [])),
        "interests": cv_payload.get("interests", []),
        "languages": cv_payload.get("languages", []),
        "headshot_path": headshot_path.as_posix() if headshot_path else None,
    }


def render_html(env: Environment, template_name: str, context: dict, debug: bool) -> str:
    template_obj = env.get_template(template_name)
    html_string = template_obj.render(**context)
    if debug:
        console.print(Panel(Syntax(html_string, "html", theme="monokai"), title="Rendered HTML"))
    return html_string


def write_pdf(html_string: str, pdf_path: Path) -> None:
    html_doc = HTML(string=html_string, base_url=str(shared.APP_ROOT))
    html_doc.write_pdf(str(pdf_path))


def generate_cvs(
    persona_id: Optional[List[str]],
    limit: Optional[int],
    text_model: str,
    template: Optional[str],
    template_strategy: str,
    output_dir: Path,
    json_input_dir: Optional[Path],
    store_json: bool,
    api_key: Optional[str],
    dry_run: bool,
    skip_existing: bool,
    seed: Optional[int],
    debug: bool,
) -> None:
    if template_strategy not in {"cycle", "random"}:
        raise typer.BadParameter("template_strategy must be one of: cycle, random")

    personas = shared.load_personas()
    json_dir = prepare_output_dirs(output_dir, store_json)
    json_input_dir = resolve_json_input_dir(json_input_dir)

    if seed is not None:
        random.seed(seed)

    client = None
    if not dry_run and not json_input_dir:
        client = shared.get_client(api_key)

    env = build_environment(shared.APP_ROOT / "templates")

    for idx, persona in enumerate(shared.yield_personas(personas, persona_id, limit)):
        pdf_path = output_dir / f"{persona['id']}.pdf"
        if skip_existing and pdf_path.exists():
            console.print(f"[yellow]{pdf_path} exists; skipping.[/yellow]")
            continue

        console.rule(f"[bold cyan]{persona['id']} - {persona['full_name']}")

        prompt_text = shared.render_prompt(CV_PROMPT_PATH, persona)
        display_prompt(prompt_text, using_disk_json=json_input_dir is not None)

        if dry_run:
            console.print("[yellow]Dry-run enabled; skipping model call and PDF generation.[/yellow]")
            continue

        json_output = load_json_output(persona, json_input_dir, prompt_text, client, text_model, debug)
        cv_payload = parse_cv_payload(json_output)
        store_json_payload(json_dir, persona["id"], cv_payload)
        template_name = choose_template(idx, template_strategy, template)
        context = build_render_context(persona, cv_payload)
        html_string = render_html(env, template_name, context, debug)
        write_pdf(html_string, pdf_path)
        console.print(f"[bold green]Saved PDF to {pdf_path} using template {template_name}[/bold green]")
