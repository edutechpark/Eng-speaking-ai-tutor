"""Migration sanity tests.

These don't require a real database — we run the migration as plain
``op.create_table`` calls against an in-memory SQLite engine and compare
the resulting table set to ``Base.metadata.create_all`` output. Any drift
between ``models.py`` and the migration script fails the test.

Skipped cleanly when SQLAlchemy / Alembic aren't installed (stdlib-only
local dev). CI runs them.
"""
from __future__ import annotations

import importlib.util
import os
import unittest


MIGRATION_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "alembic", "versions", "0001_init.py",
)


def _load_migration():
    """Import the migration module by path so we can call upgrade/downgrade
    directly with a context manager wrapped around ``op``."""
    spec = importlib.util.spec_from_file_location("migration_0001", MIGRATION_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class MigrationSanityTest(unittest.TestCase):
    def setUp(self):
        try:
            from sqlalchemy import create_engine, inspect
            from alembic.migration import MigrationContext
            from alembic.operations import Operations
        except ImportError as e:
            self.skipTest(f"SQLAlchemy or Alembic not installed: {e}")
        self._create_engine = create_engine
        self._inspect = inspect
        self._mc = MigrationContext
        self._ops = Operations

    def _apply_migration(self):
        """Run upgrade() against a fresh in-memory SQLite, return inspector."""
        engine = self._create_engine("sqlite:///:memory:")
        with engine.connect() as conn:
            ctx = self._mc.configure(conn)
            with self._ops.context(ctx):
                from alembic import op  # noqa: F401 - imports succeed once context is set
                module = _load_migration()
                # ``op`` in the migration module is the alembic.op proxy —
                # rebinding for clarity isn't needed; alembic's context manager
                # routes ``op.*`` calls to our connection.
                module.upgrade()
            conn.commit()
        return self._inspect(engine), engine

    def test_revision_metadata_set(self):
        m = _load_migration()
        self.assertEqual(m.revision, "0001")
        self.assertIsNone(m.down_revision)        # the chain root

    def test_upgrade_creates_all_expected_tables(self):
        inspector, _ = self._apply_migration()
        expected = {
            "mastery_record", "push_subscription", "placement_session",
            "srs_item", "analytics_event",
        }
        actual = set(inspector.get_table_names())
        self.assertEqual(expected, actual - {"alembic_version"})

    def test_upgrade_matches_metadata_create_all(self):
        """The migration must produce the same tables as Base.metadata.create_all.

        Hard guarantee — any model added without a matching migration trips
        this. (autogenerate is how we keep them in sync; this test is the
        backstop when someone forgets.)
        """
        from app.storage.models import Base
        # Tables from the migration:
        mig_inspector, _ = self._apply_migration()
        mig_tables = set(mig_inspector.get_table_names()) - {"alembic_version"}
        # Tables from the models directly:
        meta_engine = self._create_engine("sqlite:///:memory:")
        Base.metadata.create_all(meta_engine)
        meta_tables = set(self._inspect(meta_engine).get_table_names())
        self.assertEqual(
            mig_tables, meta_tables,
            "Drift between alembic/versions/0001_init.py and storage/models.py. "
            "Run `make db-revision M=\"...\"` to autogenerate the missing migration."
        )

    def test_downgrade_drops_every_table_upgrade_created(self):
        engine = self._create_engine("sqlite:///:memory:")
        with engine.connect() as conn:
            ctx = self._mc.configure(conn)
            with self._ops.context(ctx):
                module = _load_migration()
                module.upgrade()
                module.downgrade()
            conn.commit()
        remaining = set(self._inspect(engine).get_table_names()) - {"alembic_version"}
        self.assertEqual(remaining, set(),
                         "downgrade left tables behind: " + ", ".join(sorted(remaining)))


if __name__ == "__main__":
    unittest.main()
