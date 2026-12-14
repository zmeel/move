"""Who and why for tests that split or join days: the routes from before go to the archive."""

from move.db.models.plan_archive import JOINED, SPLIT
from move.planning.route_archive import Archiving

SPLITTING = Archiving(SPLIT, "tester")
JOINING = Archiving(JOINED, "tester")
