"""Names of the parts of a split route: 'Route (deel 1)', 'Route (deel 2)', ...

After every split or join the parts of one route are numbered again in their order, and a
route with only one part left gets its plain name back. Names a person chose are kept. Parts
of one route share their base name and the GPX file they came from.
"""

import re
from collections import Counter

PART_PATTERN = re.compile(r"(?P<base>.+) \(deel \d+\)")
NEW_PART_NUMBER = 0  # replaced by renumbered()
MAX_DAY_NAME_LENGTH = 200  # plan_days.name is String(200)
LONGEST_SUFFIX = " (deel 9999)"
MAX_BASE_LENGTH = MAX_DAY_NAME_LENGTH - len(LONGEST_SUFFIX)


def base_name(name: str) -> str:
    """'Route (deel 2)' -> 'Route'; any other name stays as it is."""
    match = PART_PATTERN.fullmatch(name)
    return match["base"] if match else name


def is_part(name: str) -> bool:
    """True for names of the form 'Route (deel n)'."""
    return PART_PATTERN.fullmatch(name) is not None


def part_name(base: str, number: int) -> str:
    """'Route (deel n)'; a long base is cut to one fixed length, so every part's name fits."""
    return f"{base[:MAX_BASE_LENGTH]} (deel {number})"


def as_part(name: str) -> str:
    """The name marked as a part; renumbered() gives it its number."""
    return part_name(base_name(name), NEW_PART_NUMBER)


def part_keys(names: list[str], sources: list[str] | None) -> list[tuple[str, str]]:
    """Which route each name belongs to: its base name and the file it came from."""
    files = sources if sources is not None else [""] * len(names)
    return [(base_name(name), source) for name, source in zip(names, files, strict=True)]


def renumbered(names: list[str], sources: list[str] | None = None) -> list[str]:
    """Number the parts of each route 1, 2, ... in order; a single part loses its number.

    Parts belong to one route when they share the base name and the source file, so two
    routes from different files that happen to share a name are numbered apart.
    """
    keys = part_keys(names, sources)
    part_counts = Counter(key for key, name in zip(keys, names, strict=True) if is_part(name))
    seen: Counter[tuple[str, str]] = Counter()
    result = []
    for key, name in zip(keys, names, strict=True):
        if not is_part(name):
            result.append(name)
            continue
        seen[key] += 1
        result.append(key[0] if part_counts[key] == 1 else part_name(key[0], seen[key]))
    return result
