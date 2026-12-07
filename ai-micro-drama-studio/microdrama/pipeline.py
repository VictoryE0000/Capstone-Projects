"""Steps 3-5: cast sheets -> keyframes -> draft clips -> final clips."""
from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from .higgsfield import Studio
from .project import Project
from .shots import (cast_prompt, keyframe_prompt, location_prompt, motion_prompt,
                    pick_shots, reference_keys)


def make_cast(studio: Studio, project: Project) -> None:
    """One portrait per character + one empty plate per location.
    Made ONCE per series and reused as references in every episode."""
    cfg, bible = studio.cfg, project.bible()
    jobs = [(f"cast/{c.id}", cast_prompt(c, bible, cfg)) for c in bible.characters]
    jobs += [(f"cast/loc-{l.id}", location_prompt(l, bible, cfg)) for l in bible.locations]
    todo = [j for j in jobs if not studio.done("cast_image", j[0])]
    studio.approve_spend("cast_image", len(todo), None, "Character sheets + location plates")
    for name, prompt in jobs:
        studio.generate("cast_image", name, project.p("media", f"{name}.png"), prompt)


def cast_file(studio: Studio, key: str) -> Optional[Path]:
    return studio.done("cast_image", key)


def make_keyframes(studio: Studio, project: Project, n: int,
                   only: Optional[List[str]] = None, redo: Optional[List[str]] = None) -> None:
    cfg, bible, ep = studio.cfg, project.bible(), project.episode(n)
    if redo:
        studio.forget("keyframe_image", redo)
    shots = pick_shots(ep, only or redo, animated_only=False)
    use_refs = bool(cfg["higgsfield"]["keyframe_image"].get("reference_arg"))
    if use_refs and not all(cast_file(studio, f"cast/{c.id}") for c in bible.characters):
        raise SystemExit("  Make the cast first (it keeps faces the same in every shot):  cast "
                         + project.name)
    todo = [s for s in shots if not studio.done("keyframe_image", s.id)]
    studio.approve_spend("keyframe_image", len(todo), n, f"Episode {n} keyframes")
    for s in shots:
        refs = [p for p in (cast_file(studio, k) for k in reference_keys(s, bible)) if p] if use_refs else None
        studio.generate(
            "keyframe_image", s.id,
            project.p("media", project.ep_dir(n), "keyframes", f"{s.id}.png"),
            keyframe_prompt(s, bible, cfg), refs=refs, episode=n,
        )


def make_videos(studio: Studio, project: Project, n: int, stage: str,
                only: Optional[List[str]] = None, redo: Optional[List[str]] = None) -> None:
    """stage = 'draft_video' (cheap test) or 'final_video' (full quality).
    Only shots with animate=true are sent. The rest become free slow zooms."""
    ep = project.episode(n)
    if redo:
        studio.forget(stage, redo)
    shots = pick_shots(ep, only or redo, animated_only=True)
    missing = [s.id for s in shots if not studio.done("keyframe_image", s.id)]
    if missing:
        raise SystemExit(f"  Make keyframes first for: {', '.join(missing)}")
    todo = [s for s in shots if not studio.done(stage, s.id)]
    label = "Draft clips (cheap preview)" if stage == "draft_video" else "Final clips"
    studio.approve_spend(stage, len(todo), n, f"Episode {n} {label}")
    folder = "draft" if stage == "draft_video" else "final"
    for s in shots:
        studio.generate(
            stage, s.id,
            project.p("media", project.ep_dir(n), folder, f"{s.id}.mp4"),
            motion_prompt(s),
            image=studio.done("keyframe_image", s.id),
            duration=s.duration_sec,
            episode=n,
        )


def estimate(studio: Studio, project: Project, n: Optional[int]) -> str:
    cfg = studio.cfg
    hf = cfg["higgsfield"]
    lines = []
    bible = project.bible()
    cast_n = len(bible.characters) + len(bible.locations)
    cast_c = cast_n * hf["cast_image"]["credits_per_call"]
    lines.append(f"Cast (once per series): {cast_n} images = ~{cast_c} credits")
    total = cast_c
    for num in ([n] if n else project.written_episodes()):
        ep = project.episode(num)
        k = len(ep.shots)
        a = sum(1 for s in ep.shots if s.animate)
        kc = k * hf["keyframe_image"]["credits_per_call"]
        dc = 0 if cfg["budget"].get("skip_drafts") else a * hf["draft_video"]["credits_per_call"]
        fc = a * hf["final_video"]["credits_per_call"]
        lines.append(
            f"Episode {num}: {k} keyframes ~{kc} + {a} drafts ~{dc} + {a} finals ~{fc}"
            f" = ~{kc + dc + fc} credits  ({k - a} free zoom shots)"
        )
        total += kc + dc + fc
    lines.append(f"TOTAL first pass: ~{total} credits (redos cost extra; edit is free)")
    return "\n".join(lines)
