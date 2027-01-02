"""Credentials for one team gateway. A name is assigned at enrollment, never by a tool."""

import hashlib
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import jwt

from .board import field


def fingerprint(token):
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass(frozen=True)
class Principal:
    account: str
    name: str


def https(url, *, local=False):
    parsed = urlsplit(url)
    if not (
        parsed.hostname
        and "@" not in parsed.netloc
        and not any(c.isspace() for c in url)
        and not parsed.username
        and not parsed.password
        and not parsed.query
        and not parsed.fragment
        and (
            parsed.scheme == "https"
            or (local and parsed.scheme == "http" and parsed.hostname == "127.0.0.1")
        )
    ):
        raise ValueError("Use an HTTPS URL without credentials, query or fragment.")
    return parsed


class Access:
    def __init__(self, root, origin=None, issuer=None, public_key=None):
        self.path = Path(root) / "access.sqlite"
        self.issuer = issuer
        self.resource = origin + "/mcp" if origin else None
        if bool(issuer) != bool(public_key):
            raise ValueError("Configure both OAuth issuer and verification key.")
        if issuer:
            https(issuer)
            from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
            from cryptography.hazmat.primitives.serialization import load_pem_public_key

            self.key = load_pem_public_key(Path(public_key).read_bytes())
            if not isinstance(self.key, RSAPublicKey) or self.key.key_size < 2048:
                raise ValueError("Use an RSA verification key of at least 2048 bits.")
        with self.db() as db:
            db.executescript("""
              CREATE TABLE IF NOT EXISTS member(
                account TEXT PRIMARY KEY, name TEXT NOT NULL, credential TEXT UNIQUE,
                issuer TEXT, subject TEXT, client TEXT, expires INTEGER NOT NULL, revoked INTEGER,
                CHECK ((credential IS NULL) != (subject IS NULL)));
              CREATE UNIQUE INDEX IF NOT EXISTS oauth_account ON member(issuer,subject,client)
                WHERE revoked IS NULL;
              CREATE TABLE IF NOT EXISTS session(
                credential TEXT PRIMARY KEY, account TEXT NOT NULL, expires INTEGER NOT NULL);
              CREATE TABLE IF NOT EXISTS switched(
                credential TEXT PRIMARY KEY, home TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS journal(
                seq INTEGER PRIMARY KEY, at INTEGER NOT NULL, account TEXT, action TEXT NOT NULL);
            """)

    @contextmanager
    def db(self):
        conn = sqlite3.connect(self.path, timeout=10)
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def grant(self, name, *, days=30, issuer=None, subject=None, client=None):
        name = field(name, 100)
        if not name.isprintable() or "," in name or not 1 <= days <= 365:
            raise ValueError("Use a single name and a lifetime of 1 to 365 days.")
        if not (all((issuer, subject, client)) or (issuer, subject, client) == (None, None, None)):
            raise ValueError("Supply issuer, subject and client ID together.")
        if issuer:
            https(issuer)
        account = secrets.token_hex(16)
        token = None if issuer else "ax_" + secrets.token_urlsafe(32)
        now = int(time.time())
        with self.db() as db:
            db.execute(
                "UPDATE member SET revoked=? WHERE expires<=? AND revoked IS NULL", (now, now)
            )
            db.execute(
                "INSERT INTO member VALUES(?,?,?,?,?,?,?,NULL)",
                (
                    account,
                    name,
                    fingerprint(token) if token else None,
                    issuer,
                    subject,
                    client,
                    now + days * 86400,
                ),
            )
            db.execute("INSERT INTO journal(at,account,action) VALUES(?,?,'grant')", (now, account))
        return account, token

    def revoke(self, account):
        now = int(time.time())
        with self.db() as db:
            if not db.execute(
                "UPDATE member SET revoked=? WHERE account=? AND revoked IS NULL", (now, account)
            ).rowcount:
                raise ValueError("No such active credential.")
            db.execute(
                "DELETE FROM session WHERE account=? OR credential IN "
                "(SELECT credential FROM switched WHERE home=?)",
                (account, account),
            )
            db.execute(
                "INSERT INTO journal(at,account,action) VALUES(?,?,'revoke')", (now, account)
            )

    def verify(self, token, *, cookie=False):
        if not token or len(token) > 8192:
            return None
        now = int(time.time())
        sql = "SELECT account,name FROM member WHERE revoked IS NULL AND expires>? AND "
        if cookie:
            sql += "account=(SELECT account FROM session WHERE credential=? AND expires>?)"
            args = (fingerprint(token), now)
        elif token.startswith("ax_"):
            sql += "credential=?"
            args = (fingerprint(token),)
        elif self.issuer and token.count(".") == 2:
            try:
                decoded = jwt.decode_complete(
                    token,
                    self.key,
                    algorithms=["RS256"],
                    issuer=self.issuer,
                    audience=self.resource,
                    options={
                        "require": ["exp", "iat", "iss", "sub", "client_id", "aud", "jti"],
                        "strict_aud": True,
                    },
                )
                claims = decoded["payload"]
                if not all(
                    isinstance(claims.get(k), str) and claims[k]
                    for k in ("sub", "client_id", "jti")
                ):
                    return None
                if decoded["header"].get("typ") != "at+jwt" or not isinstance(
                    claims["client_id"], str
                ):
                    return None
            except (jwt.InvalidTokenError, ValueError, TypeError, OverflowError):
                return None
            sql += "issuer=? AND subject=? AND client=?"
            args = (self.issuer, claims["sub"], claims["client_id"])
        else:
            return None
        with self.db() as db:
            row = db.execute(sql, (now, *args)).fetchone()
        return Principal(*row) if row else None

    def login(self, token):
        person = self.verify(token) if token.startswith("ax_") else None
        if not person:
            return None
        now = int(time.time())
        session = secrets.token_urlsafe(32)
        with self.db() as db:
            db.execute("DELETE FROM session WHERE expires<=?", (now,))
            db.execute(
                "INSERT INTO session VALUES (?,?,?)",
                (fingerprint(session), person.account, now + 28800),
            )
            db.execute(
                "INSERT INTO journal(at,account,action) VALUES(?,?,'login')", (now, person.account)
            )
        return session

    def home(self, session):
        """The person who entered a code for this browser, whoever it acts as now."""
        sql = (
            "SELECT account,name FROM member WHERE revoked IS NULL AND expires>? AND account="
            "(SELECT COALESCE(home,session.account) FROM session LEFT JOIN switched "
            "USING(credential) WHERE credential=? AND session.expires>?)"
        )
        now = int(time.time())
        with self.db() as db:
            row = db.execute(sql, (now, fingerprint(session), now)).fetchone()
        return Principal(*row) if row else None

    def switch(self, session, name, fictional):
        """Act as a fictional person, or return to your own account. Never as anyone else real."""
        home = self.home(session)
        if not home or (name != home.name and name not in fictional):
            raise ValueError("Choose yourself or a fake person.")
        now = int(time.time())
        account = home.account
        if name != home.name:
            with self.db() as db:
                row = db.execute(
                    "SELECT account FROM member WHERE name=? AND revoked IS NULL AND expires>?",
                    (name, now + 28800),
                ).fetchone()
            # The new code is discarded, so this account is reachable only by switching.
            account = row[0] if row else self.grant(name)[0]
        with self.db() as db:
            key = fingerprint(session)
            db.execute("INSERT OR IGNORE INTO switched VALUES(?,?)", (key, home.account))
            db.execute("UPDATE session SET account=? WHERE credential=?", (account, key))
            db.execute(
                "INSERT INTO journal(at,account,action) VALUES(?,?,?)",
                (now, home.account, "switched to " + name),
            )

    def record(self, action, account=None):
        with self.db() as db:
            db.execute(
                "INSERT INTO journal(at,account,action) VALUES(?,?,?)",
                (int(time.time()), account, action),
            )

    def logout(self, session):
        with self.db() as db:
            db.execute(
                "INSERT INTO journal(at,account,action) SELECT ?,account,'logout' "
                "FROM session WHERE credential=?",
                (int(time.time()), fingerprint(session)),
            )
            for table in ("session", "switched"):
                db.execute(f"DELETE FROM {table} WHERE credential=?", (fingerprint(session),))

    def list(self, events=False):
        with self.db() as db:
            db.row_factory = sqlite3.Row
            query = (
                "SELECT seq,at,journal.account,name,action "
                "FROM journal LEFT JOIN member USING(account) ORDER BY seq"
                if events
                else "SELECT account,name,expires,revoked FROM member ORDER BY rowid"
            )
            return [dict(row) for row in db.execute(query)]


def issue(access, name, path, **options):
    if not path:
        return access.grant(name, **options)[0]
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as out:
        account, token = access.grant(name, **options)
        out.write(token + "\n")
    return account
