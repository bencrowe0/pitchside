"""Generic "tables" source: a folder of parquet/CSV files, or a DuckDB database file, opened read-only.

Config: `adapter = "tables"`, `path = <folder or .duckdb file>`, optional `pattern` (glob within a folder, default
`**/*` filtered to .parquet and .csv). Each file becomes a view named after it; a database's tables become views
named `<schema>_<table>` (or just `<table>` in `main`).
"""
from __future__ import annotations

import re
from pathlib import Path

import duckdb

from .db import quote
from .sources import Capability, Source, source_type

EXTS = {".parquet", ".csv"}


def _view_name(stem: str) -> str:
    return re.sub(r"\W+", "_", stem).strip("_").lower() or "table"


@source_type("tables")
class TablesSource(Source):
    capabilities = frozenset({Capability.TABLES})

    def __init__(self, cfg, config):
        super().__init__(cfg, config)
        self.path = Path(cfg.options["path"])
        self._files: dict[str, Path] | None = None
        self._db_tables: list[tuple[str, str, str]] | None = None

    @property
    def is_database(self) -> bool:
        return self.path.is_file() and self.path.suffix.lower() in {".duckdb", ".db"}

    def files(self) -> dict[str, Path]:
        if self._files is None:
            pattern = self.cfg.options.get("pattern", "**/*")
            found = sorted(p for p in self.path.glob(pattern) if p.suffix.lower() in EXTS) if self.path.is_dir() else []
            names: dict[str, Path] = {}
            for p in found:
                n = _view_name(p.stem)
                while n in names:
                    n += "_"
                names[n] = p
            self._files = names
        return self._files

    def _tables_in_db(self) -> list[tuple[str, str, str]]:
        if self._db_tables is None:
            con = duckdb.connect(str(self.path), read_only=True)
            rows = con.execute("SELECT schema_name, table_name FROM duckdb_tables() ORDER BY 1, 2").fetchall()
            con.close()
            self._db_tables = [(s, t, t if s == "main" else f"{s}_{t}") for s, t in rows]
        return self._db_tables

    def fingerprint_files(self) -> list[Path]:
        return [self.path] if self.is_database else list(self.files().values())

    def views(self) -> list[str]:
        if self.is_database:
            return [v for _, _, v in self._tables_in_db()]
        return list(self.files())

    def register(self, con: duckdb.DuckDBPyConnection) -> None:
        if self.is_database:
            con.execute(f"ATTACH {self._lit(self.path)} AS src (READ_ONLY)")
            for schema, table, view in self._tables_in_db():
                con.execute(f"CREATE VIEW {quote(view)} AS SELECT * FROM src.{quote(schema)}.{quote(table)}")
            return
        for view, p in self.files().items():
            reader = "read_parquet" if p.suffix.lower() == ".parquet" else "read_csv_auto"
            con.execute(f"CREATE VIEW {quote(view)} AS SELECT * FROM {reader}({self._lit(p)})")

    def view_files(self, view: str) -> list[Path]:
        return [self.path] if self.is_database else ([self.files()[view]] if view in self.files() else [])

    @staticmethod
    def _lit(p: Path) -> str:
        return "'" + p.as_posix().replace("'", "''") + "'"
