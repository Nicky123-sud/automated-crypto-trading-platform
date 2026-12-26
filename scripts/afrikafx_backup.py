"""Encrypted backups of the local database, and the proof that one restores (S6-15, #333).

``scripts/afrikafx.py`` calls this for ``backup``, ``restore-check`` and ``restore``. The steps for
the person are in docs/operations/BACKUP_AND_RECOVERY.md.

**The file.** One ``afrikafx-<UTC time>.backup`` for each backup: a header (:data:`MAGIC` and a
random salt), then frames of AES-256-GCM. The key of each file is derived (HKDF-SHA-256) from
``BACKUP_KEY`` and the file's salt; each frame's nonce is its number and whether it is the last, so
a changed, reordered, missing or added byte anywhere is refused (:class:`BackupError`). The first
frame holds the facts to compare after a restore, the others ``pg_dump`` in custom format. The dump
goes from the database through memory into the encrypted file: it is never on disk in plain form.

**Facts and dump see the same moment**: both read one exported snapshot.

**The proof.** :func:`check_restore` restores a backup into a new, empty database server in its own
container, never the one in use: every table must come back row for row, the audit chain must verify
and end where it ended, the capital ledger must be the same, the migrations must run, and every user
erased since must be erased again. The container is then removed.

**What is not in it:** ``infra/compose/.env``. Without ``BACKUP_KEY`` the file cannot be opened, and
without ``TOTP_KEK``, ``PII_KEK`` and ``AUTH_HMAC_KEY`` the restored logins cannot be used.

Nothing here prints a key, a password or a row.
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import json
import os
import secrets
import subprocess  # nosec B404
import sys
import time
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import IO, Any, Final

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from sqlalchemy import (
    Connection,
    create_engine,
    func,
    literal_column,
    make_url,
    null,
    select,
    table,
    text,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.sql.elements import ColumnElement, quoted_name

from tradeapi.audit.anchor import inside_git_work_tree
from tradeapi.audit.verify import Broken, verify

ROOT: Final = Path(__file__).resolve().parents[1]
MAGIC: Final = b"AFXBAK1\n"
SALT_BYTES: Final = 16
CHUNK: Final = 1 << 20
MAX_FRAME: Final = 1 << 26  # the facts of a database far larger than this one
KEEP: Final = 14
LATE_AFTER: Final = timedelta(hours=36)  # a nightly backup, and half a day of grace
LOG_NAME: Final = "backups.jsonl"
OWNER: Final = "trading_owner"
DATABASE: Final = "trading"
RESTORING: Final = "trading_restoring"  # takes the name above only when it is complete
EMPTY: Final = "trading_empty"
MAINTENANCE: Final = "postgres"
SCRATCH_WAIT_SECONDS: Final = 60
# Public market data, millions of rows: compared by count. Every other table is compared by content.
COUNTED_ONLY: Final = frozenset({"candles"})
CONTENT_HASH: Final[ColumnElement[Any]] = literal_column(
    "md5(coalesce(string_agg(md5(t::text), '' ORDER BY md5(t::text)), ''))"
)


class BackupError(Exception):
    """Something the person can act on: ``what`` happened and ``fix``, both in plain words."""

    def __init__(self, what: str, fix: str) -> None:
        super().__init__(what)
        self.what = what
        self.fix = fix


# The encrypted file -------------------------------------------------------------------------------


def _cipher(key: bytes, salt: bytes) -> AESGCM:
    derived = HKDF(algorithm=hashes.SHA256(), length=32, salt=salt, info=MAGIC).derive(key)
    return AESGCM(derived)


def _nonce(number: int, last: bool) -> bytes:
    return number.to_bytes(11, "big") + bytes([last])


def seal(out: IO[bytes], key: bytes, frames: Iterable[bytes]) -> None:
    """Write ``frames`` encrypted to ``out``; the last one is marked as the last."""
    salt = secrets.token_bytes(SALT_BYTES)
    cipher = _cipher(key, salt)
    out.write(MAGIC + salt)

    def write(number: int, frame: bytes, last: bool) -> None:
        sealed = cipher.encrypt(_nonce(number, last), frame, MAGIC)
        out.write(len(sealed).to_bytes(4, "big") + sealed)

    number, held = 0, b""
    for frame in frames:
        if number:
            write(number - 1, held, last=False)
        number, held = number + 1, frame
    write(max(number - 1, 0), held, last=True)


def unseal(source: IO[bytes], key: bytes) -> Iterator[bytes]:
    """The frames of a sealed file. Raises :class:`BackupError` unless every byte is authentic."""
    header = source.read(len(MAGIC) + SALT_BYTES)
    if len(header) != len(MAGIC) + SALT_BYTES or not header.startswith(MAGIC):
        raise _damaged("it is not an AfrikaFX backup")
    cipher = _cipher(key, header[len(MAGIC) :])
    number = 0
    while True:
        prefix = source.read(4)
        size = int.from_bytes(prefix, "big")
        if len(prefix) != 4 or size > MAX_FRAME:
            raise _damaged("it is cut short")
        sealed = source.read(size)
        if len(sealed) != size:
            raise _damaged("it is cut short")
        for last in (False, True):
            try:
                frame = cipher.decrypt(_nonce(number, last), sealed, MAGIC)
            except InvalidTag:
                continue
            yield frame
            break
        else:
            raise _damaged("it was changed, or BACKUP_KEY is not the key it was made with")
        if last:
            if source.read(1):
                raise _damaged("something was added to it")
            return
        number += 1


def _damaged(why: str) -> BackupError:
    return BackupError(
        f"This backup cannot be used: {why}.",
        "Use an older backup. If they all fail, check that BACKUP_KEY in infra/compose/.env is the"
        " original one.",
    )


# Databases ----------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Database:
    """A PostgreSQL server in a container: ``url`` for SQL, ``inside`` to run its own programs."""

    url: str = field(repr=False)
    inside: tuple[str, ...]
    env: Mapping[str, str] = field(repr=False)

    @contextlib.contextmanager
    def connect(self) -> Iterator[Connection]:
        engine = create_engine(self.url, isolation_level="REPEATABLE READ")
        try:
            with engine.connect() as conn:
                conn.execute(text("SET TIME ZONE 'UTC'"))
                yield conn
        except SQLAlchemyError as exc:  # its own message can quote a row
            raise BackupError(
                f"The database did not answer as expected ({type(exc).__name__}).",
                "Check with the status command that AfrikaFX is started, then retry.",
            ) from None
        finally:
            engine.dispose()

    def named(self, name: str) -> Database:
        """Another database of the same server."""
        url = make_url(self.url).set(database=name).render_as_string(hide_password=False)
        return replace(self, url=url)

    def sql(self, name: str, *statements: str) -> None:
        """Each statement on its own, in the database ``name``."""
        commands = [part for one in statements for part in ("-c", one)]
        self.output("psql", "-qX", "-v", "ON_ERROR_STOP=1", "-d", name, *commands)

    def program(self, *args: str) -> tuple[str, ...]:
        return (*self.inside, *args, "-U", OWNER)

    def output(self, *args: str) -> str:
        """What one short program prints."""
        done = subprocess.run(  # nosec B603
            self.program(*args), env=dict(self.env), capture_output=True, check=False
        )
        if done.returncode != 0:
            raise _failed(args[0], done.stderr)
        return done.stdout.decode()

    def stream(self, *args: str) -> Iterator[bytes]:
        """A program's output in pieces; raises at the end if the program failed."""
        with subprocess.Popen(  # nosec B603
            self.program(*args),
            env=dict(self.env),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        ) as process:
            assert process.stdout is not None and process.stderr is not None  # noqa: S101 # nosec B101
            while piece := process.stdout.read(CHUNK):
                yield piece
            errors = process.stderr.read()
        if process.returncode != 0:
            raise _failed(args[0], errors)

    def feed(self, frames: Iterable[bytes], *args: str) -> None:
        """Give ``frames`` to a program; raises unless it took them all and succeeded."""
        with subprocess.Popen(  # nosec B603
            self.program(*args),
            env=dict(self.env),
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        ) as process:
            assert process.stdin is not None and process.stderr is not None  # noqa: S101 # nosec B101
            try:
                with contextlib.suppress(BrokenPipeError):
                    for frame in frames:
                        process.stdin.write(frame)
            except BaseException:
                process.kill()
                raise
            finally:
                with contextlib.suppress(BrokenPipeError):
                    process.stdin.close()
            errors = process.stderr.read()
        if process.returncode != 0:
            raise _failed(args[0], errors)


def _failed(program: str, errors: bytes) -> BackupError:
    # PostgreSQL's own message, first line only: its DETAIL and CONTEXT lines can quote a row.
    first = errors.decode(errors="replace").strip().partition("\n")[0][:300]
    return BackupError(f"{program} failed: {first}", "Check that AfrikaFX is started, then retry.")


def facts_of(conn: Connection) -> dict[str, Any]:
    """What a restore must bring back, without a single value from a row: for every table its row
    count and a hash of its content, the audit chain's head, and who was erased (ids only)."""
    conn.execute(text("SELECT set_config('app.scope', 'platform', false)"))
    tables = {}
    names = conn.execute(
        text(
            "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
            " WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p') ORDER BY 1"
        )
    )
    for name in names.scalars().all():
        content = null() if name in COUNTED_ONLY else CONTENT_HASH
        rows_of = table(quoted_name(name, quote=True)).alias("t")
        row = conn.execute(select(func.count(), content).select_from(rows_of)).one()
        tables[name] = [row[0], row[1]]
    head = conn.execute(text("SELECT seq, encode(hash, 'hex') FROM audit_chain_head")).one()
    return {
        "revision": conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one(),
        "tables": tables,
        "chain": [head[0], head[1]],
        "erased": erasures(conn),
    }


def erasures(conn: Connection) -> list[list[str]]:
    rows = conn.execute(
        text(
            "SELECT erasure_ref::text, user_id::text, idempotency_key::text, requested_by::text,"
            " erased_at::text FROM erasure_ledger ORDER BY erased_at"
        )
    )
    return [list(row) for row in rows]


# Taking a backup ----------------------------------------------------------------------------------


def folder_of(value: str) -> Path:
    """The backup folder; refused if it is relative or inside a Git repository."""
    path = Path(value).expanduser()
    if not value or not path.is_absolute():
        raise BackupError(
            "The backup folder must be a full path.",
            r"For example:  .\afrikafx.cmd backup --folder D:\AfrikaFX-backups",
        )
    if inside_git_work_tree(path):
        raise BackupError(
            "The backup folder is inside a Git repository.",
            "Choose a folder outside it, best on another disk. Backups must never reach Git.",
        )
    return path


def key_of(value: str) -> bytes:
    try:
        key = base64.b64decode(value, validate=True)
    except ValueError:
        key = b""
    if len(key) != 32:
        raise BackupError(
            "BACKUP_KEY in infra/compose/.env is missing or is not a valid key.",
            "Put the original value back. Existing backups cannot be opened with another one.",
        )
    return key


def backups(folder: Path) -> list[Path]:
    """The finished backups, oldest first."""
    return sorted(folder.glob("afrikafx-*.backup"))


def _log(folder: Path, **entry: Any) -> None:
    with (folder / LOG_NAME).open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps({"at": datetime.now(UTC).isoformat(), **entry}) + "\n")


def take(database: Database, folder: Path, key: bytes) -> Path:
    """One new backup, read back and checked before it counts. A failure is logged and raised;
    older backups are removed only after a success, down to :data:`KEEP`."""
    try:
        folder.mkdir(parents=True, exist_ok=True)
        path = _take(database, folder, key)
    except Exception as exc:
        why = exc.what if isinstance(exc, BackupError) else type(exc).__name__
        with contextlib.suppress(OSError):  # the folder itself may be what failed
            _log(folder, ok=False, error=why)
        _tell(database, ok=False)
        if isinstance(exc, BackupError):
            raise
        raise BackupError(
            f"The backup failed ({why}).",
            "Check that AfrikaFX is started, that the folder exists and that its disk has room.",
        ) from exc
    for old in backups(folder)[:-KEEP]:
        old.unlink()
    _tell(database, ok=True)
    return path


GOOD_RUN: Final = """
INSERT INTO backup_runs (id, finished_at, ok, last_good_at)
VALUES (1, clock_timestamp(), true, clock_timestamp())
ON CONFLICT (id) DO UPDATE SET finished_at = excluded.finished_at, ok = true,
  last_good_at = excluded.last_good_at"""
FAILED_RUN: Final = """
INSERT INTO backup_runs (id, finished_at, ok) VALUES (1, clock_timestamp(), false)
ON CONFLICT (id) DO UPDATE SET finished_at = excluded.finished_at, ok = false"""


def _tell(database: Database, *, ok: bool) -> None:
    """Tell the running system (S6-16), which raises an alert. The log above stays the record: the
    database may be down, or older than this table."""
    with contextlib.suppress(BackupError, OSError):
        database.sql(DATABASE, GOOD_RUN if ok else FAILED_RUN)


def _take(database: Database, folder: Path, key: bytes) -> Path:
    path = folder / f"afrikafx-{datetime.now(UTC):%Y%m%dT%H%M%SZ}.backup"
    partial = path.with_suffix(".partial")
    read = hashlib.sha256()

    def frames(conn: Connection) -> Iterator[bytes]:
        snapshot = conn.execute(text("SELECT pg_export_snapshot()")).scalar_one()
        facts = facts_of(conn)
        roles = database.output("pg_dumpall", "--roles-only", "--no-role-passwords")
        yield json.dumps({**facts, "roles": roles}).encode()
        for piece in database.stream("pg_dump", "-Fc", f"--snapshot={snapshot}", "-d", DATABASE):
            read.update(piece)
            yield piece

    descriptor = os.open(
        partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600
    )
    try:
        with os.fdopen(descriptor, "wb") as out:
            with database.connect() as conn:
                seal(out, key, frames(conn))
            out.flush()
            os.fsync(out.fileno())
        written = hashlib.sha256()
        with partial.open("rb") as back:
            again = unseal(back, key)
            next(again)
            for frame in again:
                written.update(frame)
        if written.digest() != read.digest():
            raise _damaged("what was written is not what was read")
        partial.rename(path)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    with path.open("rb") as back:
        digest = hashlib.file_digest(back, "sha256").hexdigest()
    _log(folder, ok=True, file=path.name, bytes=path.stat().st_size, sha256=digest)
    return path


def last_result(
    folder: Path, now: datetime | None = None, late: timedelta = LATE_AFTER
) -> tuple[bool, str]:
    """Whether the newest backup is good and recent, in words for the status report."""
    entries = []
    with contextlib.suppress(OSError):
        for line in (folder / LOG_NAME).read_text(encoding="utf-8").splitlines():
            with contextlib.suppress(ValueError):
                entries.append(json.loads(line))
    if not folder.is_dir():
        return False, f"the backup folder cannot be reached: {folder}"
    if not entries:
        return False, "no backup was made yet. Run: backup"
    last = entries[-1]
    if not last["ok"]:
        return False, f"the last backup FAILED at {last['at'][:16]} UTC: {last['error']}"
    path = folder / last["file"]
    if not path.is_file() or path.stat().st_size != last["bytes"]:
        return False, f"the last backup is missing or changed: {last['file']}"
    age = (now or datetime.now(UTC)) - datetime.fromisoformat(last["at"])
    if age > late:
        hours = age // timedelta(hours=1)
        return False, f"the last backup is {hours} hours old. Run: backup"
    return True, f"last one {last['at'][:16]} UTC, {len(backups(folder))} kept"


# Restoring ----------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Restored:
    """What one restore showed; every line is safe to publish."""

    lines: tuple[str, ...]


def restore(  # noqa: PLR0913 - the inputs of one restore
    target: Database,
    path: Path,
    key: bytes,
    say: Callable[[str], None],
    later: Later | None = None,
    *,
    for_use: bool,
) -> Restored:
    """Restore ``path`` into the empty database ``target`` and prove it. ``later`` are the erasures
    made after the backup. The file is checked to its last byte before the server is touched.

    Everything happens in a second database, which takes the real one's name only at the end: a
    restore that fails or is interrupted leaves the real one empty, and can simply be repeated.

    ``for_use``: the restored state is old, so what was stopped since must not run again. Every
    account and the platform are halted (L2, audited; a higher level stays), and every session and
    remembered device is ended."""
    say("Checking the backup file to its last byte")
    with path.open("rb") as source:
        sealed = unseal(source, key)
        facts = json.loads(next(sealed))
        size = sum(len(frame) for frame in sealed)
    # Closed only while an earlier restore changed the names, if it was interrupted there.
    target.sql(MAINTENANCE, f"ALTER DATABASE {DATABASE} ALLOW_CONNECTIONS true")
    with target.connect() as conn:
        used = conn.execute(
            text(
                "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
                " WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p')"
            )
        ).scalar_one()
    if used:
        raise BackupError(
            "The database is not empty, so nothing was restored.",
            "A restore never replaces a database in use. See BACKUP_AND_RECOVERY.md in"
            " docs/operations.",
        )
    lines = [f"Backup file: intact, {size} bytes of dump, tables at migration {facts['revision']}"]

    try:
        return _restore(target, path, key, facts, say, later or Later((), ()), lines, for_use)
    except BackupError as error:
        if not for_use:
            raise
        raise BackupError(
            error.what,
            f"{error.fix} The database is still empty: restore again before you run start.",
        ) from None


def _load(target: Database, path: Path, key: bytes, roles_sql: str) -> Database:
    """The roles, then every table, into a new second database."""
    with target.connect() as conn:  # the owner role, and all of them when a restore is repeated
        have = set(conn.execute(text("SELECT quote_ident(rolname) FROM pg_roles")).scalars())
    roles = "\n".join(
        line
        for line in roles_sql.splitlines()
        if not (line.startswith("CREATE ROLE ") and line[12:].rstrip(";") in have)
    )
    target.sql(
        MAINTENANCE,
        f"DROP DATABASE IF EXISTS {RESTORING} WITH (FORCE)",
        f"CREATE DATABASE {RESTORING} TEMPLATE template0",
    )
    target.feed([roles.encode()], "psql", "-qX", "-v", "ON_ERROR_STOP=1", "-d", RESTORING)
    fresh = target.named(RESTORING)
    fresh.sql(
        RESTORING,
        "CREATE EXTENSION IF NOT EXISTS timescaledb",
        "SELECT timescaledb_pre_restore()",
    )
    with path.open("rb") as source:
        sealed = unseal(source, key)
        next(sealed)
        fresh.feed(sealed, "pg_restore", "--exit-on-error", "-d", RESTORING)
    fresh.sql(RESTORING, "SELECT timescaledb_post_restore()")
    return fresh


def _restore(  # noqa: PLR0913, PLR0917 - the steps of one restore, split to be readable
    target: Database,
    path: Path,
    key: bytes,
    facts: dict[str, Any],
    say: Callable[[str], None],
    later: Later,
    lines: list[str],
    for_use: bool,
) -> Restored:
    say("Restoring it")
    fresh = _load(target, path, key, facts["roles"])
    say("Comparing every table with the moment of the backup")
    with fresh.connect() as conn:
        found = facts_of(conn)
        chain = verify(conn)
    wrong = sorted(
        name
        for name in facts["tables"].keys() | found["tables"].keys()
        if facts["tables"].get(name) != found["tables"].get(name)
    )
    if wrong:
        raise _damaged(f"these tables came back different: {', '.join(wrong)}")
    if isinstance(chain, Broken) or found["chain"] != facts["chain"]:
        raise _damaged("the audit log's chain does not verify")
    rows = sum(count for count, _ in found["tables"].values())
    ledger = found["tables"]["capital_ledger"][0]
    lines += [
        f"Tables: all {len(found['tables'])} identical, {rows} rows",
        f"Capital ledger: identical, {ledger} rows",
        f"Audit chain: verified, {chain.rows} rows, same last entry",
    ]

    say("Updating its tables and erasing again whoever was erased since")
    done = subprocess.run(  # nosec B603
        [sys.executable, "-m", "alembic", "-c", "db/alembic.ini", "upgrade", "head"],
        cwd=ROOT,
        env={**os.environ, "DATABASE_URL": fresh.url, "PYTHONUTF8": "1"},
        capture_output=True,
        check=False,
    )
    if done.returncode != 0:
        raise _failed("The table update", done.stderr.strip().rpartition(b"\n")[2])
    with fresh.connect() as conn:
        for row in later.erased:
            conn.execute(
                text(
                    "INSERT INTO erasure_ledger (erasure_ref, user_id, idempotency_key,"
                    " requested_by, erased_at) SELECT CAST(:ref AS uuid), u.id,"
                    " CAST(:key AS uuid), (SELECT id FROM users WHERE id = CAST(:by AS uuid)),"
                    " CAST(:at AS timestamptz) FROM users u WHERE u.id = CAST(:user AS uuid)"
                    " ON CONFLICT DO NOTHING"
                ),
                dict(zip(("ref", "user", "key", "by", "at"), row, strict=True)),
            )
        erased = conn.execute(text("SELECT reapply_erasures()")).scalar_one()
        ended = _nothing_runs(conn) if for_use else ""
        conn.commit()
        chain = verify(conn)
        revision = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    if isinstance(chain, Broken):
        raise _damaged("the audit log's chain does not verify after the update")
    lines += [
        f"Table update: at migration {revision}, audit chain still verified",
        f"Erased users: {erased} erased again",
        *(
            f"Erased users: {name} could not be read. Whoever is recorded as erased only there"
            " must be erased again by hand"
            for name in later.unread
        ),
    ]
    if for_use:
        lines.append(ended)
        _take_the_name(target)
    return Restored(tuple(lines))


def _nothing_runs(conn: Connection) -> str:
    """Halt everything and end every session, in the transaction that finishes the restore."""
    scopes = conn.execute(text("SELECT account_id FROM halt_state ORDER BY 1 NULLS FIRST"))
    raised = [
        conn.execute(
            text("SELECT halt_apply(:account, 'L2', :why, 'restore', NULL)"),
            {"account": account, "why": "restored from a backup: check it, then clear"},
        ).scalar_one()
        for account in scopes.scalars().all()
    ]
    conn.execute(text("UPDATE sessions SET revoked_at = now() WHERE revoked_at IS NULL"))
    conn.execute(text("UPDATE login_devices SET revoked_at = now() WHERE revoked_at IS NULL"))
    return (
        f"Halts: everything is halted ({raised.count('set')} raised by this restore)."
        " Every session is ended"
    )


def _take_the_name(target: Database) -> None:
    """The restored database becomes the one in use; both names change together or not at all."""
    names = (DATABASE, RESTORING)
    end = "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = "
    target.sql(
        MAINTENANCE,
        f"DROP DATABASE IF EXISTS {EMPTY}",
        # TimescaleDB's own workers connect to every database, and a name in use cannot change.
        *(f"ALTER DATABASE {name} ALLOW_CONNECTIONS false" for name in names),
        *(f"{end}'{name}'" for name in names),
        f"BEGIN; ALTER DATABASE {DATABASE} RENAME TO {EMPTY};"
        f" ALTER DATABASE {RESTORING} RENAME TO {DATABASE}; COMMIT",
        f"ALTER DATABASE {DATABASE} ALLOW_CONNECTIONS true",
        f"DROP DATABASE {EMPTY}",
    )


@dataclass(frozen=True)
class Later:
    """Who was erased after a backup was made, and the places that could not be asked."""

    erased: tuple[list[str], ...]
    unread: tuple[str, ...]


def later_erasures(folder: Path, chosen: Path, key: bytes, live: Database | None) -> Later:
    """Everyone erased after ``chosen`` was made, from the newer backups and the database in use."""
    found: dict[str, list[str]] = {}
    unread = []
    for path in backups(folder):
        if path.name > chosen.name:
            try:
                with path.open("rb") as source:
                    rows = json.loads(next(unseal(source, key)))["erased"]
            except (BackupError, OSError):
                unread.append(path.name)
            else:
                found |= {row[1]: row for row in rows}
    if live is not None:
        try:
            with live.connect() as conn:
                found |= {row[1]: row for row in erasures(conn)}
        except BackupError:
            unread.append("the database in use")
    return Later(tuple(found.values()), tuple(unread))


@contextlib.contextmanager
def scratch(image: str) -> Iterator[Database]:
    """An empty database server in its own container, on this computer only, removed at the end."""
    name = f"afrikafx-restore-check-{secrets.token_hex(4)}"
    password = secrets.token_urlsafe(24)
    env = {**os.environ, "POSTGRES_PASSWORD": password}

    def docker(*args: str) -> str:
        done = subprocess.run(  # nosec B603 B607
            ("docker", *args), env=env, capture_output=True, check=False
        )
        if done.returncode != 0:
            raise _failed("docker", done.stderr)
        return done.stdout.decode().strip()

    settings = (
        "-e",
        "POSTGRES_PASSWORD",
        "-e",
        f"POSTGRES_USER={OWNER}",
        "-e",
        f"POSTGRES_DB={DATABASE}",
    )
    try:
        docker("run", "-d", "--name", name, *settings, "-p", "127.0.0.1::5432", image)
        port = docker("port", name, "5432/tcp").rpartition(":")[2]
        database = Database(
            f"postgresql+psycopg://{OWNER}:{password}@127.0.0.1:{port}/{DATABASE}",
            ("docker", "exec", "-i", name),
            env,
        )
        deadline = time.monotonic() + SCRATCH_WAIT_SECONDS
        while True:
            # Over TCP: the image's first, private start answers on the socket only.
            try:
                database.output("pg_isready", "-h", "127.0.0.1", "-d", DATABASE)
                break
            except BackupError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(1)
        yield database
    finally:
        with contextlib.suppress(BackupError):
            docker("rm", "-f", "-v", name)


def check_restore(  # noqa: PLR0913, PLR0917 - each is one input of the drill
    folder: Path,
    key: bytes,
    image: str,
    live: Database | None,
    say: Callable[[str], None],
    chosen: Path | None = None,
) -> Restored:
    """The restore drill, on the newest backup unless ``chosen``; its report stays in the folder."""
    path = chosen or next(iter(reversed(backups(folder))), None)
    if path is None or not path.is_file():
        raise BackupError("There is no backup to check.", r"Make one first:  .\afrikafx.cmd backup")
    say(f"Checking {path.name} in a separate, temporary database")
    later = later_erasures(folder, path, key, live)
    started = time.monotonic()
    with scratch(image) as database:
        result = restore(database, path, key, say, later, for_use=False)
    lines = (
        f"Restore check of {path.name}: PASSED",
        *result.lines,
        f"Time taken: {time.monotonic() - started:.0f} s",
    )
    report = folder / f"restore-check-{datetime.now(UTC):%Y%m%dT%H%M%SZ}.txt"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return Restored(lines)
