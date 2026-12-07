from sqlite_utils import Migrations

from .m001_initialize import APPLICATION_ID as APPLICATION_ID
from .m001_initialize import initialize_database
from .m002_gnucash_snapshot import create_snapshot_tables
from .m003_full_snapshot import expand_snapshot
from .m004_gnucash_slots import create_slots
from .m005_market_data import create_market_data

migrations = Migrations("fot")
migrations(name="001_initialize")(initialize_database)
migrations(name="002_gnucash_snapshot")(create_snapshot_tables)
migrations(name="003_full_snapshot")(expand_snapshot)
migrations(name="004_gnucash_slots")(create_slots)
migrations(name="005_market_data")(create_market_data)
