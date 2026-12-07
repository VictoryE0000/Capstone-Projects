"""Builds the final prompts sent to Higgsfield from the bible + shot list."""
from __future__ import annotations

from typing import List, Optional

from .schema import Character, Episode, Location, SeriesBible, Shot


def style_line(bible: SeriesBible, cfg: dict) -> str:
    return (bible.visual_style or cfg["style"]["default_look"]).strip().rstrip(".")


def cast_prompt(c: Character, bible: SeriesBible, cfg: dict) -> str:
    """One clean reference portrait per character. Reused for every keyframe."""
    return (
        f"Character reference portrait of {c.name}, {c.age} years old. {c.look}. "
        f"Wearing {c.wardrobe}. Head and shoulders, facing the camera, neutral but intense "
        f"expression, plain dark grey studio background, soft key light, sharp focus on the face. "
        f"{style_line(bible, cfg)}. {cfg['style']['negative']}."
    )


def location_prompt(loc: Location, bible: SeriesBible, cfg: dict) -> str:
    return (
        f"Empty establishing shot of {loc.name}: {loc.look}. No people. "
        f"{style_line(bible, cfg)}. {cfg['style']['negative']}."
    )


def keyframe_prompt(shot: Shot, bible: SeriesBible, cfg: dict) -> str:
    prompt = shot.image_prompt.strip().rstrip(".")
    style = style_line(bible, cfg)
    if style.lower()[:40] not in prompt.lower():
        prompt += f". {style}"
    return f"{prompt}. Vertical 9:16 frame. {cfg['style']['negative']}."


def motion_prompt(shot: Shot) -> str:
    return shot.motion_prompt.strip()


def character(bible: SeriesBible, cid: str) -> Optional[Character]:
    return next((c for c in bible.characters if c.id == cid), None)


def location(bible: SeriesBible, lid: str) -> Optional[Location]:
    return next((l for l in bible.locations if l.id == lid), None)


def reference_keys(shot: Shot, bible: SeriesBible) -> List[str]:
    """Cast images to lock this shot to: its characters, then its location."""
    keys = [f"cast/{cid}" for cid in shot.character_ids if character(bible, cid)]
    if location(bible, shot.location_id):
        keys.append(f"cast/loc-{shot.location_id}")
    return keys[:4]


def pick_shots(ep: Episode, only: Optional[List[str]], animated_only: bool) -> List[Shot]:
    shots = [s for s in ep.shots if s.animate] if animated_only else list(ep.shots)
    if only:
        wanted = {o.strip().upper() for o in only}
        shots = [s for s in shots if s.id.upper() in wanted]
    return shots
