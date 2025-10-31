from __future__ import annotations

from typing import List, Optional

from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax

from scripts.core import shared


console = Console()

CV_PROMPT_PATH = shared.PROMPT_DIR / "cv_structured_prompt.txt"
DEFAULT_TEXT_MODEL = shared.DEFAULT_TEXT_MODEL


def generate_prompts(
    persona_id: Optional[List[str]],
    limit: Optional[int],
    model: str,
    api_key: Optional[str],
    dry_run: bool,
) -> None:
    personas = shared.load_personas()
    client = shared.get_client(api_key) if not dry_run else None

    for persona in shared.yield_personas(personas, persona_id, limit):
        console.rule(f"[bold cyan]{persona['id']} - {persona['full_name']}")
        prompt_text = shared.render_prompt(CV_PROMPT_PATH, persona)
        console.print(Panel(Syntax(prompt_text, "markdown", theme="monokai", line_numbers=False), title="CV Prompt"))

        if client:
            console.print("[bold green]LLM Output:[/bold green]")
            output = shared.invoke_text_model(client, model, prompt_text)
            console.print(Syntax(output, "json", theme="monokai", line_numbers=False))
