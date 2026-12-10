"""Names of the parts of a split route: 'Route (deel 1)', 'Route (deel 2)', ...

After every split or join the parts of one route are numbered again in their order, and a
route with only one part left gets its plain name back. Names a person chose are kept.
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


def renumbered(names: list[str]) -> list[str]:
    """Number the parts of each route 1, 2, ... in order; a single part loses its number."""
    part_counts = Counter(base_name(name) for name in names if is_part(name))
    seen: Counter[str] = Counter()
    result = []
    for name in names:
        if not is_part(name):
            result.append(name)
            continue
        base = base_name(name)
        seen[base] += 1
        result.append(base if part_counts[base] == 1 else part_name(base, seen[base]))
    return result
