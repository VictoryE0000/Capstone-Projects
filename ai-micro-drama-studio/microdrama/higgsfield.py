"""Talks to Higgsfield: uploads, images, videos, with a cache and a credit budget.

How it keeps credits low
  * Every result is saved in state.json. Running a step again never pays twice;
    only shots you ask to redo (--redo) are generated again.
  * Before a step it counts the paid calls, shows the cost and asks first.
  * It stops before going over budget.max_credits_per_episode.
  * --dry-run makes free placeholder files, so you can test the whole
    pipeline (and the final edit) without spending anything.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import httpx

from .project import Project

IMAGE_STAGES = {"cast_image", "keyframe_image"}


class BudgetError(SystemExit):
    pass


class Studio:
    def __init__(self, project: Project, cfg: dict, dry_run: bool = False, yes: bool = False):
        self.project = project
        self.cfg = cfg
        self.hf = cfg["higgsfield"]
        self.dry_run = dry_run
        self.yes = yes

    # ------------------------------------------------------------ jobs
    def job_key(self, stage: str, name: str) -> str:
        # Dry-run placeholders are kept apart so a real run never reuses them.
        return f"{'dry-run|' if self.dry_run else ''}{stage}:{name}"

    def done(self, stage: str, name: str) -> Optional[Path]:
        job = self.project.state()["jobs"].get(self.job_key(stage, name))
        if job and Path(job["file"]).exists():
            return Path(job["file"])
        return None

    def forget(self, stage: str, names: Iterable[str]) -> None:
        state = self.project.state()
        for n in names:
            state["jobs"].pop(self.job_key(stage, n), None)
        self.project.save_state(state)

    def cost(self, stage: str) -> int:
        return int(self.hf[stage].get("credits_per_call", 0))

    # ------------------------------------------------------------ budget
    def approve_spend(self, stage: str, todo: int, episode: Optional[int], label: str) -> None:
        if todo == 0:
            print(f"  Nothing new to make for {label}: everything is already saved.")
            return
        credits = todo * self.cost(stage)
        state = self.project.state()
        bucket = f"ep{episode:02d}" if episode else "cast"
        spent = state["spent"].get(bucket, 0)
        limit = self.cfg["budget"]["max_credits_per_episode"]
        tag = " (DRY RUN - free placeholders)" if self.dry_run else ""
        print(f"\n  {label}: {todo} new item(s) x {self.cost(stage)} = ~{credits} credits{tag}")
        if episode:
            print(f"  Spent on this episode so far: ~{spent} of {limit} budget")
        if not self.dry_run and episode and spent + credits > limit:
            raise BudgetError(
                f"  Stopped: this would go over your budget ({spent + credits} > {limit}).\n"
                "  Mark fewer shots animate=true in the episode file, use --only, or raise\n"
                "  budget.max_credits_per_episode in config.yaml."
            )
        if self.dry_run or self.yes or not self.cfg["budget"].get("ask_before_spending", True):
            return
        answer = input("  Go ahead? [y/N] ").strip().lower()
        if answer not in ("y", "yes"):
            raise SystemExit("  Cancelled. Nothing was spent.")

    def _record_spend(self, stage: str, episode: Optional[int]) -> None:
        if self.dry_run:
            return
        state = self.project.state()
        bucket = f"ep{episode:02d}" if episode else "cast"
        state["spent"][bucket] = state["spent"].get(bucket, 0) + self.cost(stage)
        self.project.save_state(state)

    # ------------------------------------------------------------ generate
    def generate(
        self,
        stage: str,
        name: str,
        out: Path,
        prompt: str,
        image: Optional[Path] = None,
        refs: Optional[List[Path]] = None,
        duration: int = 5,
        episode: Optional[int] = None,
    ) -> Path:
        cached = self.done(stage, name)
        if cached:
            return cached

        spec = self.hf[stage]
        values = {
            "prompt": prompt,
            "aspect_ratio": self.cfg["format"]["aspect_ratio"],
            "duration": duration,
            "seed": int(hashlib.md5(name.encode()).hexdigest()[:6], 16),
        }
        if self.dry_run:
            out = self.project.dir / "dry-run" / out.relative_to(self.project.dir)
        out.parent.mkdir(parents=True, exist_ok=True)
        print(f"    - {name} ...", end="", flush=True)

        if self.dry_run:
            if image is not None:
                values["image_url"] = "dry-run://" + image.name
            _render_args(spec["args"], values)  # checks the template
            _placeholder(out, name, stage, duration)
            request_id, url = "dry-run", ""
        else:
            if image is not None:
                values["image_url"] = self.upload(image)
            args = _render_args(spec["args"], values)
            ref_arg = spec.get("reference_arg")
            if ref_arg and refs:
                args[ref_arg] = [self.upload(r) for r in refs]
            request_id, result = _submit(spec["model"], args)
            url = _find_output_url(result, video=stage not in IMAGE_STAGES)
            _download(url, out)
            self._record_spend(stage, episode)

        state = self.project.state()
        state["jobs"][self.job_key(stage, name)] = {
            "file": str(out),
            "request_id": request_id,
            "url": url,
            "model": spec["model"],
            "prompt": prompt,
        }
        self.project.save_state(state)
        print(" done")
        return out

    def upload(self, path: Path) -> str:
        state = self.project.state()
        digest = hashlib.md5(path.read_bytes()).hexdigest()
        if digest in state["uploads"]:
            return state["uploads"][digest]
        import higgsfield_client

        url = higgsfield_client.upload_file(str(path))
        state = self.project.state()
        state["uploads"][digest] = url
        self.project.save_state(state)
        return url


# ---------------------------------------------------------------- helpers
def _render_args(template: Dict[str, Any], values: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for key, val in template.items():
        if isinstance(val, str) and val.startswith("{") and val.endswith("}") and val[1:-1] in values:
            out[key] = values[val[1:-1]]  # keep numbers as numbers
        elif isinstance(val, str):
            try:
                out[key] = val.format(**values)
            except KeyError as e:
                raise SystemExit(f"config.yaml: unknown placeholder {e} in argument '{key}'")
        else:
            out[key] = val
    return out


def _submit(model: str, args: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    import higgsfield_client
    from higgsfield_client import Cancelled, Failed, NSFW

    try:
        controller = higgsfield_client.submit(model, arguments=args)
        final = None
        for status in controller.poll_request_status(delay=3):
            final = status
        if isinstance(final, NSFW):
            raise SystemExit(
                f"\n  Higgsfield flagged this prompt as unsafe ({model}). Soften the wording "
                "in the episode file and run again with --redo for this shot."
            )
        if isinstance(final, (Failed, Cancelled)):
            raise SystemExit(f"\n  Higgsfield could not finish this job ({model}). Run the same command again.")
        return controller.request_id, controller.get()
    except higgsfield_client.CredentialsMissedError:
        raise SystemExit("\n  Higgsfield key missing. Put HF_API_KEY and HF_API_SECRET in your .env file.")
    except higgsfield_client.InsufficientCreditsError:
        raise SystemExit("\n  Your Higgsfield account is out of credits. Top up, then run the same command.")
    except higgsfield_client.HiggsfieldClientError as e:
        raise SystemExit(f"\n  Higgsfield error for model '{model}': {e}\n"
                         "  Check the model ID and argument names in config.yaml "
                         "(run `check-models`).")


def _find_output_url(result: Any, video: bool) -> str:
    """Finds the image or video link in a Higgsfield result, whatever its shape."""
    wanted = (".mp4", ".mov", ".webm") if video else (".png", ".jpg", ".jpeg", ".webp")
    found: List[str] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
        elif isinstance(node, str) and node.startswith("http"):
            found.append(node)

    for key in (("video", "videos") if video else ("images", "image")):
        if isinstance(result, dict) and key in result:
            walk(result[key])
    walk(result)
    for url in found:
        if url.split("?")[0].lower().endswith(wanted):
            return url
    if found:
        return found[0]
    raise SystemExit(f"\n  No output link in the Higgsfield result:\n{json.dumps(result, indent=2)[:1500]}")


def _download(url: str, out: Path) -> None:
    with httpx.stream("GET", url, timeout=300, follow_redirects=True) as r:
        r.raise_for_status()
        with open(out, "wb") as f:
            for chunk in r.iter_bytes():
                f.write(chunk)


def _placeholder(out: Path, name: str, stage: str, duration: int) -> None:
    """Free stand-in files for --dry-run (a coloured frame or clip)."""
    h = hashlib.md5(name.encode()).hexdigest()
    color = f"0x{h[:2]}{h[2:4]}{h[4:6]}"
    if stage in IMAGE_STAGES:
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
               f"color=c={color}:s=1080x1920", "-frames:v", "1", str(out)]
    else:
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
               f"color=c={color}:s=1080x1920:r=30:d={duration}",
               "-vf", "noise=alls=20:allf=t", "-pix_fmt", "yuv420p", str(out)]
    try:
        subprocess.run(cmd, check=True)
    except FileNotFoundError:
        sys.exit("ffmpeg is not installed. See README, step 1.")
