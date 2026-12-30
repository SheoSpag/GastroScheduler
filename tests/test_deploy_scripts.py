"""
What deploy/update.sh and deploy/restore.sh decide, with a docker that only writes down what it is asked. That
the containers really work is checked by the job "deployment" of the CI, which has a real one.
"""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
SH, GIT = shutil.which("sh"), shutil.which("git")
pytestmark = pytest.mark.skipif(not SH or not GIT, reason="Needs sh and git")

DOCKER = r"""#!/bin/sh
echo "$APP_VERSION|$ALLOW_NEWER_SCHEMA|$*" >> "$FAKE/calls"
case "$*" in
    "version "*) echo "${FAKE_ENGINE:-28.3.2}" ;;
    "image inspect "*) [ ! -f "$FAKE/no-image" ] ;;
    *"to_regclass('alembic_version')"*) [ ! -f "$FAKE/starting" ] || exit 2; [ -f "$FAKE/data" ] && echo t || echo f ;;
    *"count(*) FROM company"*) cat "$FAKE/companies" 2>/dev/null || echo 3 ;;
    *"RENAME TO gastro_before"*) [ ! -f "$FAKE/rename-fails" ] ;;
    *" run "*" backup now") [ ! -f "$FAKE/backup-fails" ] ;;
    *" run "*" validate "*) [ ! -f "$FAKE/caddy-fails" ] ;;
    *" pg_restore "*) cat >/dev/null; [ ! -f "$FAKE/dump-fails" ] ;;
    *" up "*" app caddy") ! grep -qx "$APP_VERSION" "$FAKE/broken" 2>/dev/null ;;
esac
"""


class Server:
    def __init__(self, folder):
        self.folder, self.fake = folder / "app", folder / "fake"
        (self.fake / "bin").mkdir(parents=True)
        (self.fake / "bin" / "docker").write_text(DOCKER, encoding="utf-8", newline="\n")
        (self.fake / "bin" / "docker").chmod(0o755)
        shutil.copytree(ROOT / "deploy", self.folder / "deploy")
        (self.folder / ".gitignore").write_text(".env.*\n.deployed\n", encoding="utf-8")
        self.git("init", "-q")
        self.commit("one")
        (self.folder / ".env.production").write_text("DOMAIN=localhost\n", encoding="utf-8")

    def git(self, *words):
        options = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.autocrlf=false", "-c", "core.hooksPath=/dev/null"]
        return subprocess.run([GIT, *options, *words], cwd=self.folder, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, text):
        (self.folder / "main.py").write_text(text, encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-qm", text)
        return self.version

    @property
    def version(self):
        return self.git("rev-parse", "--short=12", "HEAD")

    @property
    def deployed(self):
        file = self.folder / ".deployed"
        return dict(line.split("=") for line in file.read_text().split()) if file.exists() else None

    def state(self, name, text=""):
        (self.fake / name).write_text(text, newline="\n")

    def run(self, script, *words, **environment):
        self.state("calls")
        path = str(self.fake / "bin") + os.pathsep + os.environ["PATH"]
        clean = {key: value for key, value in os.environ.items() if key not in ("APP_VERSION", "ALLOW_NEWER_SCHEMA", "ENV_FILE")}
        # Git Bash puts its own folders before the PATH it gets, but it has no docker in them.
        return subprocess.run(
            [SH, f"deploy/{script}", *words], cwd=self.folder, capture_output=True, text=True, encoding="utf-8", input="",
            env={**clean, "PATH": path, "FAKE": self.fake.as_posix(), **environment},
        )

    def calls(self, part):
        return [line for line in (self.fake / "calls").read_text(encoding="utf-8").splitlines() if part in line]


@pytest.fixture
def server(tmp_path):
    return Server(tmp_path)


def test_the_first_time_there_is_nothing_to_store(server):
    result = server.run("update.sh")
    assert result.returncode == 0, result.stderr
    assert server.deployed == {"APP_VERSION": server.version, "ALLOW_NEWER_SCHEMA": "false"}
    assert not server.calls("backup now") and server.calls(" up -d --no-recreate --wait db")


def test_an_update_makes_a_backup_first(server):
    server.run("update.sh")
    server.state("data")
    new = server.commit("two")
    assert server.run("update.sh").returncode == 0
    order = [line for line in server.calls("") if "backup now" in line or "app caddy" in line]
    assert [("backup now" in line) for line in order] == [True, False] and all(line.startswith(new) for line in order)
    assert server.deployed["APP_VERSION"] == new


def test_a_database_with_data_is_stored_also_without_the_file(server):
    """The file .deployed can be missing: after moving the server, or if it was deployed in another way."""
    server.state("data")
    server.state("backup-fails")
    result = server.run("update.sh")
    assert result.returncode == 1 and "--without-backup" in result.stderr
    assert not server.calls("app caddy") and server.deployed is None
    assert server.run("update.sh", "--without-backup").returncode == 0


def test_a_database_that_does_not_answer_is_not_an_empty_one(server):
    server.run("update.sh")
    old = server.version
    server.state("data")
    server.state("starting")
    server.commit("two")
    result = server.run("update.sh")
    assert result.returncode == 1 and "does not say if it has data" in result.stderr
    assert not server.calls("app caddy") and server.deployed["APP_VERSION"] == server.version == old
    # A version that repairs the database can still be put in production
    server.git("checkout", "-q", "-")
    assert server.run("update.sh", "--without-backup").returncode == 0
    assert server.deployed["APP_VERSION"] == server.version != old


def test_going_back(server):
    server.run("update.sh")
    old = server.version
    server.state("data")
    broken = server.commit("broken")
    server.state("broken", broken + "\n")
    result = server.run("update.sh")
    assert result.returncode == 1 and f"Version {old} is running again" in result.stderr
    # The one that runs is the one that is checked out, and it stays able to use the newer tables after a restart
    assert server.version == old and server.deployed == {"APP_VERSION": old, "ALLOW_NEWER_SCHEMA": "true"}
    assert server.calls("app caddy")[-1].startswith(f"{old}|true|")
    # Repeating it does not forget that the tables are of a newer one
    assert server.run("update.sh").returncode == 0
    assert server.deployed == {"APP_VERSION": old, "ALLOW_NEWER_SCHEMA": "true"}
    # What comes next is a normal update
    server.git("checkout", "-q", "-")
    fixed = server.commit("fixed")
    assert server.run("update.sh").returncode == 0
    assert server.deployed == {"APP_VERSION": fixed, "ALLOW_NEWER_SCHEMA": "false"}


@pytest.mark.parametrize("problem, text", [("caddy-fails", "Caddyfile"), ("backup-fails", "--without-backup"), ("engine", "Docker Engine 28"), ("dirty", "changes that are not in any version"), ("option", "--without-backup")])
def test_when_nothing_is_done(server, problem, text):
    server.run("update.sh")
    before, old = server.deployed, server.version
    new = server.commit("two")
    server.state("data")
    if problem.endswith("-fails"):
        server.state(problem)
    if problem == "dirty":
        (server.folder / "main.py").write_text("by hand", encoding="utf-8")
    result = server.run("update.sh", *(["--what"] if problem == "option" else []), FAKE_ENGINE="24.0.7" if problem == "engine" else "28.0.0")
    assert result.returncode != 0 and text in result.stderr + result.stdout
    assert server.deployed == before and not server.calls("app caddy")
    # The next command uses the files of the version that runs
    if problem not in ("dirty", "option"):
        assert server.version == old and f"git checkout {new}" in result.stderr


def test_restoring(server):
    assert "Run deploy/update.sh first" in server.run("restore.sh", "--replace").stderr
    server.run("update.sh")
    server.state("no-image")
    assert server.run("restore.sh", "--replace").returncode == 1 and not server.calls("pg_restore")
    (server.fake / "no-image").unlink()

    server.state("dump-fails")
    assert server.run("restore.sh", "--replace").returncode != 0
    assert not server.calls(" stop app") and not server.calls("RENAME")  # the application has not even stopped

    (server.fake / "dump-fails").unlink()
    server.state("companies", "0")
    assert "That backup is empty" in server.run("restore.sh", "--replace").stderr and not server.calls(" stop app")
    (server.fake / "companies").unlink()

    server.state("rename-fails")
    assert server.run("restore.sh", "--replace").returncode == 1
    assert "compose" in server.calls(" up -d --no-build")[-1]  # the site is not left stopped
    (server.fake / "rename-fails").unlink()

    result = server.run("restore.sh", "--replace")
    assert result.returncode == 0, result.stderr
    assert "-U gastro" in server.calls("pg_restore")[0]  # and not the administrator: a file can bring code
    # Every call knows which version runs
    calls = server.calls("|compose ")
    assert calls and all("--env-file .deployed" in line for line in calls)


def test_the_file_of_caddy_makes_a_new_container(server):
    def seen():
        (server.fake / "bin" / "docker").write_text('#!/bin/sh\necho "$CADDYFILE_HASH"\n', encoding="utf-8", newline="\n")
        return server.run("compose.sh", "ps").stdout
    before = seen()
    assert before.strip() and seen() == before
    with open(server.folder / "deploy" / "Caddyfile", "a", encoding="utf-8") as file:
        file.write("# changed\n")
    assert seen() != before
