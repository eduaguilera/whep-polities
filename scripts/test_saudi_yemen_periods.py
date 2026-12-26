#!/usr/bin/env python3
"""Keep the Saudi/Yemen source footprints on the same side of the 2000 border change.

CShapes 2.0 GW 670 and 678 both change on 2000-06-12. UNTS 2389,
I-43167 records legal entry into force on 2000-07-04. These tests enforce
an explicit annual-2000 representation, not daily statistical precision.
"""
from pathlib import Path
import re
import sys
import unittest

import yaml

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from _common import DEAD_STATUS  # noqa: E402

ROOT = SCRIPTS_DIR.parent
_FM_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---(?:\r?\n|\Z)", re.DOTALL)


def _parse_frontmatter(text: str) -> str | None:
    match = _FM_RE.match(text)
    if not match:
        return None
    return match.group(1)


def _is_int_year(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def reporting_period(iso3: str, year: int, wiki_dir: Path | None = None):
    polities_dir = wiki_dir if wiki_dir is not None else ROOT / "wiki" / "polities"
    matches = []
    for path in sorted(polities_dir.glob("*.md")):
        if path.name.startswith("_"):
            continue
        text = path.read_text(encoding="utf-8")
        fm_text = _parse_frontmatter(text)
        if not fm_text or iso3 not in fm_text:
            continue
        row = yaml.safe_load(fm_text)
        if not isinstance(row, dict):
            continue
        start_year = row.get("start_year")
        end_year = row.get("end_year")
        if (
            row.get("iso3") == iso3
            and row.get("status") not in DEAD_STATUS
            and _is_int_year(start_year)
            and _is_int_year(end_year)
            and start_year <= year < end_year
        ):
            matches.append(row)
    return matches


class SaudiYemenPeriods(unittest.TestCase):
    def test_source_features_follow_the_territorial_transition(self):
        # The independently inspected original source has coherent pre/post
        # pairs with zero overlap. Mixing Saudi1935 with Yemen2000 instead
        # duplicates about 2.994 million hectares before simplification.
        for year in (1990, 1999, 2000, 2001, 2015):
            for iso3, before, gwcode in (("SAU", 1935, 670), ("YEM", 1990, 678)):
                with self.subTest(iso3=iso3, year=year):
                    rows = reporting_period(iso3, year)
                    self.assertEqual(len(rows), 1)
                    row = rows[0]
                    self.assertEqual(row["polygon_source"], "cshapes-2.0")
                    self.assertEqual(row["polygon_feature_id"], gwcode)
                    self.assertEqual(
                        row["polygon_feature_year"], before if year < 2000 else 2000
                    )


if __name__ == "__main__":
    unittest.main()
