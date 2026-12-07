"""Step 1: idea -> series bible -> episode shot lists (written by Claude).

Two ways to run it:
  * Automatic: uses your Anthropic API key.
  * Manual (no API key): writes a prompt file you paste into any chatbot,
    then you import the JSON it gives back.
"""
from __future__ import annotations

import json
from typing import Optional, Type

from pydantic import BaseModel, ValidationError

from .project import Project
from .prompts import BIBLE_TASK, DRAMA_RULES, EPISODE_TASK
from .schema import Episode, SeriesBible


# ---------------------------------------------------------------- prompts
def bible_prompt(project: Project, cfg: dict) -> str:
    episodes = project.state().get("episodes_planned", 1)
    return BIBLE_TASK.format(
        episodes=episodes,
        idea=project.idea,
        language=cfg["format"]["language"],
        default_look=cfg["style"]["default_look"],
    )


def episode_prompt(project: Project, cfg: dict, number: int) -> str:
    fmt = cfg["format"]
    bible = project.bible()
    previous = ""
    if number > 1 and project.has_episode(number - 1):
        prev = project.episode(number - 1)
        previous = (
            f"PREVIOUS EPISODE ({prev.number}: {prev.title}) SYNOPSIS:\n{prev.synopsis}\n"
            f"IT ENDED ON THIS CLIFFHANGER - pay it off in the first 3 seconds:\n{prev.cliffhanger}"
        )
    shots = max(4, fmt["episode_length_sec"] // fmt["shot_length_sec"])
    return EPISODE_TASK.format(
        number=number,
        bible=bible.model_dump_json(indent=2),
        previous=previous,
        length=fmt["episode_length_sec"],
        shot_len=fmt["shot_length_sec"],
        min_shots=max(4, shots - 3),
        max_shots=shots + 2,
        max_animated=fmt["max_animated_shots"],
        language=fmt["language"],
    )


# ---------------------------------------------------------------- Claude
def _ask_claude(cfg: dict, task: str, schema: Type[BaseModel]) -> BaseModel:
    import anthropic

    w = cfg["writer"]
    client = anthropic.Anthropic()
    try:
        # Streaming keeps long answers from timing out.
        with client.beta.messages.stream(
            model=w["model"],
            max_tokens=w.get("max_tokens", 32000),
            system=DRAMA_RULES,
            thinking={"type": "adaptive"},
            output_config={"effort": w.get("effort", "high")},
            # If the main model declines a request, the API retries it on a
            # fallback model inside the same call.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": task}],
            output_format=schema,
        ) as stream:
            for _ in stream.text_stream:
                print(".", end="", flush=True)
            response = stream.get_final_message()
        print()
    except anthropic.AuthenticationError:
        raise SystemExit(
            "Claude key missing or wrong. Put ANTHROPIC_API_KEY in your .env file "
            "(or run `ant auth login`), or use the free manual mode: `manual <project>`."
        )
    except anthropic.RateLimitError:
        raise SystemExit("Claude is rate limited right now. Wait a minute and run the same command again.")
    except anthropic.APIConnectionError:
        raise SystemExit("Could not reach Claude. Check your internet connection and try again.")

    if response.stop_reason == "refusal":
        raise SystemExit(
            "Claude declined to write this story. Make the idea suitable for mainstream "
            "social platforms and try again."
        )
    if response.stop_reason == "max_tokens":
        raise SystemExit("The answer was cut off. Raise writer.max_tokens in config.yaml and run again.")
    if response.parsed_output is None:
        raise SystemExit("Claude's answer could not be read. Run the same command again.")
    return response.parsed_output


def write_bible(project: Project, cfg: dict) -> SeriesBible:
    bible = _ask_claude(cfg, bible_prompt(project, cfg), SeriesBible)
    project.save_bible(bible)
    return bible


def write_episode(project: Project, cfg: dict, number: int) -> Episode:
    ep = _ask_claude(cfg, episode_prompt(project, cfg, number), Episode)
    ep.number = number
    _cap_animated(ep, cfg["format"]["max_animated_shots"])
    project.save_episode(ep)
    return ep


def _cap_animated(ep: Episode, cap: int) -> None:
    """Keep at most `cap` paid clips: hook and cliffhanger first, then twists."""
    order = {"hook": 0, "cliffhanger": 1, "twist": 2, "climax": 3, "escalation": 4, "setup": 5}
    animated = sorted((s for s in ep.shots if s.animate), key=lambda s: order.get(s.beat, 9))
    for shot in animated[cap:]:
        shot.animate = False


# ---------------------------------------------------------------- manual mode
MANUAL_HEADER = """\
# Paste everything below the line into ChatGPT, Claude, Gemini or any chatbot.
# Then save ONLY the JSON it replies with as a file, and run:
#     python -m microdrama import {name} that-file.json
# -----------------------------------------------------------------------------

{rules}

{task}

Reply with ONE JSON object only (no commentary, no markdown fences) that matches
this JSON Schema exactly:

{schema}
"""


def manual_prompt(project: Project, cfg: dict, number: Optional[int]) -> str:
    if number is None:
        task, schema = bible_prompt(project, cfg), SeriesBible
    else:
        task, schema = episode_prompt(project, cfg, number), Episode
    return MANUAL_HEADER.format(
        name=project.name,
        rules=DRAMA_RULES,
        task=task,
        schema=json.dumps(schema.model_json_schema(), indent=2),
    )


def import_json(project: Project, cfg: dict, text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[text.find("{"):]
    text = text[text.find("{"): text.rfind("}") + 1]
    data = json.loads(text)
    try:
        if "characters" in data:
            project.save_bible(SeriesBible.model_validate(data))
            return "bible"
        ep = Episode.model_validate(data)
    except ValidationError as e:
        raise SystemExit(f"That JSON does not match the format. Details:\n{e}")
    _cap_animated(ep, cfg["format"]["max_animated_shots"])
    project.save_episode(ep)
    return f"episode {ep.number}"
