"""Real PostgreSQL integration test; only self-created synthetic archives."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import arc_private_schema_export as export


class SyntheticPostgresIntegration(unittest.TestCase):
    def test_export_and_restore_only_schema_and_revision(self):
        bindir = Path(os.environ["ARC_TEST_PG_BINDIR"]).resolve()
        tools = {name: str(bindir / name) for name in
                 ("initdb", "pg_ctl", "psql", "pg_dump", "pg_restore")}
        for name, path in tools.items():
            self.assertTrue(Path(path).is_file(), name)
        with tempfile.TemporaryDirectory(prefix="arc-fixture-") as tmp:
            root = Path(tmp).resolve()
            data, socket = root / "data", root / "socket"
            socket.mkdir(mode=0o700)
            candidate_root = root / "review"
            candidate_root.mkdir(mode=0o700)
            env = {k: os.environ[k] for k in ("PATH", "LANG", "LC_ALL")
                   if k in os.environ}
            env["HOME"] = str(root)

            def run(name, *args, **kwargs):
                return subprocess.run([tools[name], *map(str, args)],
                                      env=env, check=True, capture_output=True,
                                      text=True, timeout=90, **kwargs)

            def sql(database, command):
                return run("psql", "-X", "-w", "-v", "ON_ERROR_STOP=1",
                           "-h", socket, "-p", "15432", "-U", "arc_fixture",
                           "-d", database, "-At", "-c", command).stdout.strip()

            run("initdb", "-D", data, "-U", "arc_fixture", "-A", "trust",
                "--no-locale", "--encoding=UTF8")
            try:
                # Socket-only, private directory. Never publish a TCP port.
                options = "-h '' -k " + shlex.quote(str(socket)) + " -p 15432"
                run("pg_ctl", "-D", data, "-l", root / "postgres.log",
                    "-o", options, "-w", "start")
                sql("postgres", "CREATE DATABASE fixture_source")
                sql("postgres", "CREATE DATABASE fixture_restore")
                sql("fixture_source", """
                    CREATE TABLE public.alembic_version(version_num varchar(32) PRIMARY KEY);
                    CREATE TABLE public.users(id integer PRIMARY KEY, label text);
                    CREATE TABLE public.businesses(id integer PRIMARY KEY, label text);
                    INSERT INTO public.alembic_version VALUES ('fixture_baseline');
                    INSERT INTO public.users VALUES (1, 'ARC_SYNTHETIC_USER_ROW');
                    INSERT INTO public.businesses VALUES (1, 'ARC_SYNTHETIC_BUSINESS_ROW');
                """)
                self.assertEqual(sql("fixture_source",
                    "SELECT (SELECT count(*) FROM users) || ':' || (SELECT count(*) FROM businesses)"),
                    "1:1")
                archive = root / "fixture.input"
                run("pg_dump", "-Fc", "--no-owner", "--no-acl", "-h", socket,
                    "-p", "15432", "-U", "arc_fixture", "-d", "fixture_source",
                    "-f", archive)
                archive.chmod(0o600)

                # The test owns the archive and supplies its digest internally.
                # CLI still refuses CI and pins the historical archive digest.
                with patch.dict(os.environ, {"PATH": env.get("PATH", "/usr/bin:/bin"),
                                             "ARC_PRIVATE_SCHEMA_REVIEW_CONFIRMED": "1"},
                                clear=True):
                    result = export.export_candidate(
                        archive, candidate_root, expected_sha=export.sha256(archive),
                        restore_bin=tools["pg_restore"])
                for name in ("schema.review.sql", "revision.review.sql"):
                    output = (result / name).read_bytes()
                    self.assertNotIn(b"ARC_SYNTHETIC_USER_ROW", output)
                    self.assertNotIn(b"ARC_SYNTHETIC_BUSINESS_ROW", output)
                self.assertIn(b"fixture_baseline", (result / "revision.review.sql").read_bytes())
                for name in ("schema.review.sql", "revision.review.sql"):
                    run("psql", "-X", "-w", "-v", "ON_ERROR_STOP=1",
                        "-h", socket, "-p", "15432", "-U", "arc_fixture",
                        "-d", "fixture_restore", "-f", result / name)
                self.assertEqual(sql("fixture_restore",
                    "SELECT (SELECT count(*) FROM users) || ':' || (SELECT count(*) FROM businesses)"),
                    "0:0")
                self.assertEqual(sql("fixture_restore",
                    "SELECT version_num FROM alembic_version"), "fixture_baseline")
                print("ARC_PRIVATE_SCHEMA_REAL_PG_FIXTURE=PASS")
            finally:
                if (data / "postmaster.pid").exists():
                    run("pg_ctl", "-D", data, "-m", "fast", "-w", "stop")


if __name__ == "__main__":
    unittest.main()
