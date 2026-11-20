"""Session Postgres for store tests. Uses DATABASE_URL when compose already provides one."""

from __future__ import annotations

import os
import subprocess
import time
import uuid

import pytest


@pytest.fixture(scope="session")
def database_url() -> str:
    external = os.environ.get("DATABASE_URL")
    if external:
        yield external
        return
    name = f"lexsentinel-pg-{uuid.uuid4().hex[:8]}"
    subprocess.run(
        [
            "docker",
            "run",
            "-d",
            "--name",
            name,
            "-e",
            "POSTGRES_USER=lexsentinel",
            "-e",
            "POSTGRES_PASSWORD=lexsentinel",
            "-e",
            "POSTGRES_DB=lexsentinel",
            "-p",
            "127.0.0.1::5432",
            "pgvector/pgvector:pg16",
        ],
        check=True,
        capture_output=True,
    )
    try:
        deadline = time.time() + 60
        while time.time() < deadline:
            probe = subprocess.run(
                ["docker", "exec", name, "pg_isready", "-U", "lexsentinel"],
                capture_output=True,
            )
            if probe.returncode == 0:
                break
            time.sleep(0.4)
        else:
            logs = subprocess.run(["docker", "logs", name], capture_output=True, text=True)
            raise RuntimeError(logs.stderr[-500:])
        mapping = subprocess.check_output(["docker", "port", name, "5432"], text=True).strip()
        port = mapping.splitlines()[0].rsplit(":", 1)[-1]
        yield f"postgresql://lexsentinel:lexsentinel@127.0.0.1:{port}/lexsentinel"
    finally:
        subprocess.run(["docker", "rm", "-f", name], check=False, capture_output=True)
