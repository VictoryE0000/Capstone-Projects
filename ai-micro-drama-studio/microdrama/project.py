"""Project folders, settings and saved state."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from .schema import Episode, SeriesBible

ROOT = Path(__file__).resolve().parent.parent
PROJECTS_DIR = ROOT / "projects"


def load_config(path: Optional[Path] = None) -> Dict[str, Any]:
    path = path or ROOT / "config.yaml"
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:48] or "my-drama"


class Project:
    """One series lives in projects/<name>/ :

    idea.txt            your idea
    bible.json          characters, places, look, episode plan
    episodes/ep01.json  the shot list for episode 1 (edit it freely)
    media/cast/         character sheets and location plates
    media/ep01/         keyframes/, draft/, final/
    output/ep01.mp4     the finished episode
    state.json          what was already generated (so you never pay twice)
    """

    def __init__(self, name: str):
        self.name = slugify(name)
        self.dir = PROJECTS_DIR / self.name

    # ---------- paths ----------
    @property
    def exists(self) -> bool:
        return (self.dir / "idea.txt").exists()

    def p(self, *parts: str) -> Path:
        path = self.dir.joinpath(*parts)
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def ep_dir(self, n: int) -> str:
        return f"ep{n:02d}"

    # ---------- idea ----------
    def create(self, idea: str, episodes: int) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        self.p("idea.txt").write_text(idea.strip() + "\n", encoding="utf-8")
        state = self.state()
        state["episodes_planned"] = episodes
        self.save_state(state)

    @property
    def idea(self) -> str:
        return self.p("idea.txt").read_text(encoding="utf-8").strip()

    # ---------- bible / episodes ----------
    def has_bible(self) -> bool:
        return (self.dir / "bible.json").exists()

    def bible(self) -> SeriesBible:
        return SeriesBible.model_validate_json(self.p("bible.json").read_text(encoding="utf-8"))

    def save_bible(self, bible: SeriesBible) -> Path:
        path = self.p("bible.json")
        path.write_text(bible.model_dump_json(indent=2), encoding="utf-8")
        return path

    def episode_path(self, n: int) -> Path:
        return self.p("episodes", f"{self.ep_dir(n)}.json")

    def has_episode(self, n: int) -> bool:
        return (self.dir / "episodes" / f"{self.ep_dir(n)}.json").exists()

    def episode(self, n: int) -> Episode:
        if not self.has_episode(n):
            raise SystemExit(f"Episode {n} is not written yet. Run: write {self.name} --episode {n}")
        return Episode.model_validate_json(self.episode_path(n).read_text(encoding="utf-8"))

    def save_episode(self, ep: Episode) -> Path:
        path = self.episode_path(ep.number)
        path.write_text(ep.model_dump_json(indent=2), encoding="utf-8")
        return path

    def written_episodes(self) -> List[int]:
        folder = self.dir / "episodes"
        if not folder.exists():
            return []
        return sorted(int(p.stem[2:]) for p in folder.glob("ep*.json") if p.stem[2:].isdigit())

    # ---------- state (cache of everything generated) ----------
    def state(self) -> Dict[str, Any]:
        path = self.dir / "state.json"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        return {"jobs": {}, "uploads": {}, "spent": {}}

    def save_state(self, state: Dict[str, Any]) -> None:
        state.setdefault("jobs", {})
        state.setdefault("uploads", {})
        state.setdefault("spent", {})
        self.p("state.json").write_text(json.dumps(state, indent=2), encoding="utf-8")
