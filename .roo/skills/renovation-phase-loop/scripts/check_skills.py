#!/usr/bin/env python3
"""Validate project skills under .roo/skills: frontmatter name/description,
name == directory, and relative markdown links resolve. Stdlib only."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # .roo/skills/<skill>/scripts -> repo root is parents[3]? adjust below
# parents: [0]=scripts [1]=<skill> [2]=skills [3]=.roo [4]=repo root
ROOT = Path(__file__).resolve().parents[4]
SKILLS = ROOT / ".roo" / "skills"
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")

errors: list[str] = []
count = 0
for skill_md in sorted(SKILLS.glob("*/SKILL.md")):
    count += 1
    text = skill_md.read_text(encoding="utf-8")
    dirname = skill_md.parent.name
    if not text.startswith("---\n"):
        errors.append(f"{skill_md}: missing frontmatter")
        continue
    fm = text.split("---\n", 2)[1]
    fields = {}
    for line in fm.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            fields[k.strip()] = v.strip()
    name = fields.get("name", "")
    desc = fields.get("description", "")
    if not NAME_RE.match(name) or len(name) > 64:
        errors.append(f"{skill_md}: bad name {name!r}")
    if name != dirname:
        errors.append(f"{skill_md}: name {name!r} != directory {dirname!r}")
    if not desc or len(desc) > 1024:
        errors.append(f"{skill_md}: description length {len(desc)} (need 1-1024)")
    for target in LINK_RE.findall(text):
        if target.startswith(("http://", "https://", "#", "mailto:")):
            continue
        path = (skill_md.parent / target.split("#")[0]).resolve()
        if not path.exists():
            errors.append(f"{skill_md}: broken link {target!r}")

if count == 0:
    errors.append(f"no skills found under {SKILLS}")
for e in errors:
    print(f"ERROR: {e}")
print(f"checked {count} skill(s), {len(errors)} error(s)")
sys.exit(1 if errors else 0)
