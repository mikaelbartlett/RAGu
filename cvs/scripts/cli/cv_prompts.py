from __future__ import annotations

from typing import List, Optional, cast

import typer

from scripts.core import cv_prompts as prompt_service
from scripts.core import shared


app = typer.Typer(help="Generate CV prompts and optionally invoke Google GenAI.")


@app.command("generate")
def generate_prompts(
    persona_id: Optional[List[str]] = cast(Optional[List[str]], shared.persona_id_option()),
    limit: Optional[int] = cast(Optional[int], shared.limit_option()),
    model: str = typer.Option(
        prompt_service.DEFAULT_TEXT_MODEL,
        "--model",
        "-m",
        help="Google GenAI model to use.",
    ),
    api_key: Optional[str] = shared.api_key_option(),
    dry_run: bool = typer.Option(
        True,
        "--dry-run/--no-dry-run",
        help="Render prompts without calling the model (default). Use --no-dry-run to invoke the API.",
    ),
) -> None:
    prompt_service.generate_prompts(
        persona_id=persona_id,
        limit=limit,
        model=model,
        api_key=api_key,
        dry_run=dry_run,
    )


if __name__ == "__main__":
    app()
