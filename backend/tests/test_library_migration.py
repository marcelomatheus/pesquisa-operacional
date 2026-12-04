"""Exercise production Alembic revisions against a real SQL database."""
from pathlib import Path

import sqlalchemy as sa
from alembic import command
from alembic.config import Config

def test_migrations_create_library_schema(tmp_path, monkeypatch):
    database = tmp_path / "library.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+pysqlite:///{database}")
    root = Path(__file__).resolve().parents[1]
    configuration = Config(str(root / "alembic.ini"))
    configuration.set_main_option("script_location", str(root / "alembic"))
    configuration.set_main_option("prepend_sys_path", str(root / "src"))
    command.upgrade(configuration, "head")
    engine = sa.create_engine(f"sqlite+pysqlite:///{database}")
    tables = set(sa.inspect(engine).get_table_names())
    assert {"pivonauta_users", "pivonauta_models", "pivonauta_model_shares", "alembic_version"} <= tables
    with engine.connect() as connection:
        version = connection.execute(sa.text("SELECT version_num FROM alembic_version")).scalar_one()
    assert version == "0001_library"
    engine.dispose()
