from __future__ import annotations

from pathlib import Path
from typing import List, Optional, cast

import typer

from scripts.core import render as render_service
from scripts.core import shared


app = typer.Typer(help="Render CV PDFs using Jinja2 templates and WeasyPrint.")


@app.command("generate")
def render_cvs(
    persona_id: Optional[List[str]] = cast(Optional[List[str]], shared.persona_id_option()),
    limit: Optional[int] = cast(Optional[int], shared.limit_option()),
    text_model: str = typer.Option(
        shared.DEFAULT_TEXT_MODEL,
        "--text-model",
        help="Google GenAI text model used to generate CV JSON.",
    ),
    template: Optional[str] = typer.Option(
        None,
        "--template",
        help=f"Specific template file to use (choices: {', '.join(render_service.TEMPLATE_FILES)}).",
    ),
    template_strategy: str = typer.Option(
        render_service.DEFAULT_TEMPLATE_STRATEGY,
        "--template-strategy",
        help="How to pick templates when --template is not provided. Options: cycle, random.",
    ),
    output_dir: Path = typer.Option(
        shared.APP_ROOT / "output" / "pdf",
        "--output-dir",
        help="Directory for generated PDFs.",
    ),
    json_input_dir: Optional[Path] = typer.Option(
        None,
        "--json-input-dir",
        help="Directory containing pre-generated CV JSON files (skip LLM calls).",
    ),
    store_json: bool = typer.Option(
        False,
        "--store-json/--no-store-json",
        help="Persist generated CV JSON alongside PDFs.",
    ),
    api_key: Optional[str] = shared.api_key_option(),
    dry_run: bool = typer.Option(
        False,
        "--dry-run/--no-dry-run",
        help="Render HTML but skip PDF generation and API calls.",
    ),
    skip_existing: bool = typer.Option(
        True,
        "--skip-existing/--no-skip-existing",
        help="Skip personas whose PDF already exists (default: skip).",
    ),
    seed: Optional[int] = typer.Option(None, "--seed", help="Seed for random template selection."),
    debug: bool = typer.Option(False, "--debug", help="Print intermediate outputs for troubleshooting."),
) -> None:
    render_service.generate_cvs(
        persona_id=persona_id,
        limit=limit,
        text_model=text_model,
        template=template,
        template_strategy=template_strategy,
        output_dir=output_dir,
        json_input_dir=json_input_dir,
        store_json=store_json,
        api_key=api_key,
        dry_run=dry_run,
        skip_existing=skip_existing,
        seed=seed,
        debug=debug,
    )


if __name__ == "__main__":
    app()
