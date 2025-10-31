from __future__ import annotations

from pathlib import Path
from typing import List, Optional, cast

import typer

from scripts.core import headshot as headshot_service
from scripts.core import shared


app = typer.Typer(help="Generate headshot prompts and images using Google GenAI.")


@app.command("generate")
def generate_headshots(
    persona_id: Optional[List[str]] = cast(Optional[List[str]], shared.persona_id_option()),
    limit: Optional[int] = cast(Optional[int], shared.limit_option()),
    text_model: str = typer.Option(
        headshot_service.DEFAULT_TEXT_MODEL,
        "--text-model",
        help="Google GenAI text model used to craft the image prompt.",
    ),
    image_model: str = typer.Option(
        headshot_service.DEFAULT_IMAGE_MODEL,
        "--image-model",
        help="Google GenAI image model for headshot generation.",
    ),
    api_key: Optional[str] = shared.api_key_option(),
    dry_run: bool = typer.Option(
        True,
        "--dry-run/--no-dry-run",
        help="Render prompt templates without invoking models (default). Use --no-dry-run to call the APIs.",
    ),
    headshot_dir: Path = typer.Option(
        shared.HEADSHOT_OUTPUT_DIR,
        "--headshot-dir",
        file_okay=False,
        help=f"Directory to store generated headshots (default: {shared.HEADSHOT_OUTPUT_DIR})",
    ),
    skip_existing: bool = typer.Option(
        True,
        "--skip-existing/--no-skip-existing",
        help="Skip personas that already have a headshot file present (default: skip).",
    ),
    update_personas: bool = typer.Option(
        False,
        "--update-personas/--no-update-personas",
        help="Update personas.yaml with the generated headshot path.",
    ),
    debug: bool = typer.Option(False, "--debug", help="Print intermediate prompts and raw responses."),
) -> None:
    headshot_service.generate_headshots(
        persona_id=persona_id,
        limit=limit,
        text_model=text_model,
        image_model=image_model,
        api_key=api_key,
        dry_run=dry_run,
        headshot_dir=headshot_dir,
        skip_existing=skip_existing,
        update_personas=update_personas,
        debug=debug,
    )


if __name__ == "__main__":
    app()
