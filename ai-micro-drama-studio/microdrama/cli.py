"""Command line for AI Micro Drama Studio.  Run:  python -m microdrama --help"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from dotenv import load_dotenv

from .project import ROOT, Project, load_config

BANNER = "AI MICRO DRAMA STUDIO"


def _ids(value):
    return [v.strip() for v in value.split(",") if v.strip()] if value else None


def _project(name: str) -> Project:
    p = Project(name)
    if not p.exists:
        raise SystemExit(f"No project called '{p.name}'. Start one with:  new {p.name} --idea \"...\"")
    return p


def _studio(args, project, cfg):
    from .higgsfield import Studio
    return Studio(project, cfg, dry_run=args.dry_run, yes=args.yes)


def _need_bible(project):
    if not project.has_bible():
        raise SystemExit(f"Write the story first:  write {project.name}")


# ------------------------------------------------------------------ commands
def cmd_new(args, cfg):
    idea = args.idea or (Path(args.idea_file).read_text(encoding="utf-8") if args.idea_file else None)
    if not idea:
        print("Type or paste your idea / story, then press Enter twice:")
        lines = []
        for line in sys.stdin:
            if not line.strip() and lines:
                break
            lines.append(line)
        idea = "".join(lines)
    if not idea.strip():
        raise SystemExit("The idea is empty.")
    p = Project(args.name)
    p.create(idea, args.episodes)
    print(f"Created project '{p.name}' ({args.episodes} episode(s)) in {p.dir}")
    print(f"Next:  python -m microdrama write {p.name}      (or `manual {p.name}` without an API key)")


def cmd_write(args, cfg):
    from . import writer
    p = _project(args.name)
    if not p.has_bible() or args.rewrite_bible:
        print("Writing the series bible (characters, places, look, episode plan)...")
        b = writer.write_bible(p, cfg)
        print(f"  '{b.title}' - {b.logline}")
    plan = len(p.bible().episodes)
    numbers = [args.episode] if args.episode else [n for n in range(1, plan + 1) if not p.has_episode(n)]
    if args.episode and p.has_episode(args.episode) and not args.force:
        raise SystemExit(f"Episode {args.episode} already exists. Add --force to rewrite it.")
    for n in numbers:
        print(f"Writing episode {n} shot list...")
        ep = writer.write_episode(p, cfg, n)
        paid = sum(1 for s in ep.shots if s.animate)
        print(f"  Ep {n}: '{ep.title}' - {len(ep.shots)} shots, {paid} paid clips. Hook: {ep.hook_text}")
    from .pack import production_pack
    print(f"Production pack: {production_pack(p, cfg)}")
    print(f"Next: check the story in {p.dir / 'episodes'}, then  python -m microdrama estimate {p.name}")


def cmd_manual(args, cfg):
    from .writer import manual_prompt
    p = _project(args.name)
    if args.episode and not p.has_bible():
        raise SystemExit("Do the bible first: run `manual` without --episode.")
    text = manual_prompt(p, cfg, args.episode)
    out = p.p(f"MANUAL_PROMPT_{'bible' if not args.episode else f'ep{args.episode:02d}'}.txt")
    out.write_text(text, encoding="utf-8")
    print(f"Prompt saved to {out}\nPaste it into any chatbot, save the JSON reply, then run:\n"
          f"  python -m microdrama import {p.name} reply.json")


def cmd_import(args, cfg):
    from .writer import import_json
    p = _project(args.name)
    what = import_json(p, cfg, Path(args.file).read_text(encoding="utf-8"))
    print(f"Imported {what}.")
    if p.has_bible() and p.written_episodes():
        from .pack import production_pack
        print(f"Production pack: {production_pack(p, cfg)}")


def cmd_pack(args, cfg):
    from .pack import production_pack
    p = _project(args.name)
    _need_bible(p)
    print(f"Production pack: {production_pack(p, cfg)}\nAll prompts as a spreadsheet: {p.dir / 'prompts.csv'}")


def cmd_estimate(args, cfg):
    from .pipeline import estimate
    p = _project(args.name)
    _need_bible(p)
    print(estimate(_studio(args, p, cfg), p, args.episode))


def cmd_cast(args, cfg):
    from .pipeline import make_cast
    p = _project(args.name)
    _need_bible(p)
    s = _studio(args, p, cfg)
    if args.redo:
        s.forget("cast_image", [f"cast/{r}" for r in _ids(args.redo)])
    make_cast(s, p)
    print(f"Cast saved in {p.dir / 'media' / 'cast'}. Check the faces before you go on.")


def cmd_keyframes(args, cfg):
    from .pack import review_page
    from .pipeline import make_keyframes
    p = _project(args.name)
    s = _studio(args, p, cfg)
    make_keyframes(s, p, args.episode, only=_ids(args.only), redo=_ids(args.redo))
    print(f"Review page: {review_page(s, p, args.episode)}")


def _videos(args, cfg, stage):
    from .pack import review_page
    from .pipeline import make_videos
    p = _project(args.name)
    s = _studio(args, p, cfg)
    make_videos(s, p, args.episode, stage, only=_ids(args.only), redo=_ids(args.redo))
    print(f"Review page: {review_page(s, p, args.episode)}")


def cmd_draft(args, cfg):
    _videos(args, cfg, "draft_video")


def cmd_final(args, cfg):
    _videos(args, cfg, "final_video")


def cmd_review(args, cfg):
    from .pack import review_page
    p = _project(args.name)
    print(f"Review page: {review_page(_studio(args, p, cfg), p, args.episode)}")


def cmd_edit(args, cfg):
    from .assemble import assemble
    p = _project(args.name)
    out = assemble(_studio(args, p, cfg), p, args.episode, allow_draft=not args.final_only)
    print(f"\nFINISHED EPISODE: {out}")


def cmd_make(args, cfg):
    """The guided flow: does every step in order and stops to let you check."""
    from . import pipeline
    from .assemble import assemble
    from .pack import production_pack, review_page
    p = _project(args.name)
    n = args.episode
    if not p.has_bible() or not p.has_episode(n):
        cmd_write(argparse.Namespace(name=p.name, episode=n, force=False, rewrite_bible=False), cfg)
    production_pack(p, cfg)
    s = _studio(args, p, cfg)
    print("\n" + pipeline.estimate(s, p, n))

    def pause(msg):
        if args.yes or args.dry_run:
            return
        input(f"\n>> {msg}\n   Press Enter to continue (Ctrl+C to stop and fix things first)... ")

    print("\n[1/5] Cast")
    pipeline.make_cast(s, p)
    pause(f"Check the faces in {p.dir / 'media' / 'cast'}. Redo one with: cast {p.name} --redo ID")
    print("\n[2/5] Keyframes")
    pipeline.make_keyframes(s, p, n)
    pause(f"Open {review_page(s, p, n)} and check every frame. "
          f"Redo with: keyframes {p.name} --episode {n} --redo SHOT-ID")
    if not cfg["budget"].get("skip_drafts"):
        print("\n[3/5] Draft clips")
        pipeline.make_videos(s, p, n, "draft_video")
        pause(f"Watch the drafts in {review_page(s, p, n)}. Fix motion prompts before the final.")
    print("\n[4/5] Final clips")
    pipeline.make_videos(s, p, n, "final_video")
    print("\n[5/5] Edit")
    print(f"\nFINISHED EPISODE: {assemble(s, p, n)}")


def cmd_check_models(args, cfg):
    """Sends one tiny test job per model so you know your config.yaml is right."""
    from .higgsfield import _find_output_url, _render_args, _submit
    hf = cfg["higgsfield"]
    print("This sends ONE real job per model and uses credits:")
    for stage in ("cast_image", "keyframe_image", "draft_video", "final_video"):
        print(f"  {stage}: {hf[stage]['model']} (~{hf[stage]['credits_per_call']} credits)")
    if not args.yes and input("Go ahead? [y/N] ").strip().lower() not in ("y", "yes"):
        return
    vals = {"prompt": "a lighthouse on a cliff at dusk, cinematic", "aspect_ratio": cfg["format"]["aspect_ratio"],
            "duration": cfg["format"]["shot_length_sec"], "seed": 1}
    _, res = _submit(hf["cast_image"]["model"], _render_args(hf["cast_image"]["args"], vals))
    img = _find_output_url(res, video=False)
    print(f"  cast_image OK -> {img}")
    for stage in ("keyframe_image", "draft_video", "final_video"):
        args_ = _render_args(hf[stage]["args"], {**vals, "image_url": img})
        if hf[stage].get("reference_arg"):
            args_[hf[stage]["reference_arg"]] = [img]
        _, res = _submit(hf[stage]["model"], args_)
        print(f"  {stage} OK -> {_find_output_url(res, video=stage.endswith('video'))}")


# ------------------------------------------------------------------ parser
def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="python -m microdrama", description=BANNER +
                                 " - turn any idea into a finished AI micro drama series.")
    ap.add_argument("--config", help="path to another config.yaml (e.g. one per client)")
    ap.add_argument("--dry-run", action="store_true", help="free test run with placeholder images/clips")
    ap.add_argument("-y", "--yes", action="store_true", help="don't ask before spending credits")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help_, ep=False, ep_required=False, ids=False):
        sp = sub.add_parser(name, help=help_)
        sp.add_argument("name", help="project name")
        if ep:
            sp.add_argument("--episode", "-e", type=int, required=ep_required)
        if ids:
            sp.add_argument("--only", help="only these shot ids, e.g. E1-S01,E1-S04")
            sp.add_argument("--redo", help="make these shot ids again (pays again), e.g. E1-S03")
        sp.set_defaults(fn=fn)
        return sp

    sp = add("new", cmd_new, "1. start a project from your idea or story")
    sp.add_argument("--idea", help="the idea in quotes")
    sp.add_argument("--idea-file", help="or a .txt file with your story")
    sp.add_argument("--episodes", type=int, default=1, help="how many episodes in the series (default 1)")

    sp = add("write", cmd_write, "2. Claude writes the bible + episode shot lists + all prompts", ep=True)
    sp.add_argument("--force", action="store_true", help="rewrite an existing episode")
    sp.add_argument("--rewrite-bible", action="store_true", help="rewrite the series bible")
    add("manual", cmd_manual, "2b. no API key? get a prompt to paste into any chatbot", ep=True)
    sp = add("import", cmd_import, "2c. import the JSON a chatbot gave you")
    sp.add_argument("file")
    add("pack", cmd_pack, "rebuild PRODUCTION_PACK.md and prompts.csv")
    add("estimate", cmd_estimate, "show the credit cost before generating", ep=True)
    sp = add("cast", cmd_cast, "3. character sheets + location plates (once per series)")
    sp.add_argument("--redo", help="character/location ids to make again, e.g. maya,loc-office")
    add("keyframes", cmd_keyframes, "4. one image per shot", ep=True, ep_required=True, ids=True)
    add("draft", cmd_draft, "5a. cheap preview clips for animated shots", ep=True, ep_required=True, ids=True)
    add("final", cmd_final, "5b. full-quality clips for approved shots", ep=True, ep_required=True, ids=True)
    add("review", cmd_review, "open a contact sheet of the episode", ep=True, ep_required=True)
    sp = add("edit", cmd_edit, "6. free final edit: captions, hook, end card, music", ep=True, ep_required=True)
    sp.add_argument("--final-only", action="store_true", help="don't use draft clips in the edit")
    add("make", cmd_make, "do everything for one episode, step by step", ep=True, ep_required=True)

    sp = sub.add_parser("check-models", help="test the Higgsfield model IDs in config.yaml")
    sp.set_defaults(fn=cmd_check_models)
    return ap


def main(argv=None) -> None:
    load_dotenv(ROOT / ".env")
    args = build_parser().parse_args(argv)
    cfg = load_config(Path(args.config) if args.config else None)
    try:
        args.fn(args, cfg)
    except KeyboardInterrupt:
        print("\nStopped. Everything made so far is saved; run the same command to continue.")
