"""Small sqlite3-like connection to Turso over HTTPS."""
import base64
import os
import sqlite3
import requests


def _encode(value):
    if value is None:
        return {"type": "null"}
    if isinstance(value, int):
        return {"type": "integer", "value": str(int(value))}
    if isinstance(value, float):
        return {"type": "float", "value": value}
    if isinstance(value, str):
        return {"type": "text", "value": value}
    if isinstance(value, bytes):
        return {"type": "blob", "base64": base64.b64encode(value).decode()}
    raise sqlite3.InterfaceError("Unsupported value type")


def _decode(cell):
    if cell["type"] == "null":
        return None
    if cell["type"] == "integer":
        return int(cell["value"])
    if cell["type"] == "blob":
        data = cell["base64"]
        return base64.b64decode(data + "=" * (-len(data) % 4))
    return cell["value"]


class Row(tuple):
    def __new__(cls, names, values):
        row = super().__new__(cls, values)
        row._names = names
        return row

    def __getitem__(self, key):
        if isinstance(key, str):
            key = [n.lower() for n in self._names].index(key.lower())
        return super().__getitem__(key)

    def keys(self):
        return list(self._names)


class Cursor:
    def __init__(self, connection):
        self.connection = connection
        self._rows = []
        self.lastrowid = None
        self.rowcount = -1

    def execute(self, sql, params=()):
        self.connection._run(self, sql, params)
        return self

    def fetchone(self):
        return self._rows.pop(0) if self._rows else None

    def fetchall(self):
        rows, self._rows = self._rows, []
        return rows

    def __iter__(self):
        return iter(self.fetchall())

    def close(self):
        self._rows = []


class Connection:
    def __init__(self, url, token):
        self.url = url.replace("libsql://", "https://")
        self.headers = {"Authorization": "Bearer " + token}
        self.http = requests.Session()
        self.baton = None
        self.in_transaction = False
        self.row_factory = None

    def cursor(self):
        return Cursor(self)

    def execute(self, sql, params=()):
        return self.cursor().execute(sql, params)

    def _send(self, items):
        try:
            reply = self.http.post(
                self.url + "/v2/pipeline", headers=self.headers,
                json={"baton": self.baton, "requests": items}, timeout=15)
            reply.raise_for_status()
            data = reply.json()
        except (requests.RequestException, ValueError) as error:
            self.baton, self.in_transaction = None, False
            raise sqlite3.OperationalError("Database connection failed") from error
        self.baton = data.get("baton")
        self.url = data.get("base_url") or self.url
        first = data["results"][0]
        if first["type"] == "error":
            message = first["error"].get("message", "Database error")
            code = str(first["error"].get("code"))
            if "constraint" in (code + message).lower():
                raise sqlite3.IntegrityError(message)
            raise sqlite3.OperationalError(message)
        return first["response"]

    def _run(self, cursor, sql, params):
        word = sql.split(None, 1)[0].upper()
        if word in ("INSERT", "UPDATE", "DELETE", "REPLACE") and not self.in_transaction:
            self.execute("BEGIN")
        statement = {"sql": sql}
        if isinstance(params, dict):
            statement["named_args"] = [
                {"name": k, "value": _encode(v)} for k, v in params.items()]
        else:
            statement["args"] = [_encode(v) for v in params]
        ending = word in ("COMMIT", "END", "ROLLBACK")
        keep_open = word == "BEGIN" or (self.in_transaction and not ending)
        items = [{"type": "execute", "stmt": statement}]
        if not keep_open:
            items.append({"type": "close"})
        result = self._send(items)["result"]
        self.in_transaction = keep_open

        names = [c["name"] for c in result["cols"]]
        cursor._rows = [Row(names, [_decode(c) for c in r]) for r in result["rows"]]
        rowid = result.get("last_insert_rowid")
        cursor.lastrowid = int(rowid) if rowid is not None else None
        changed = word in ("INSERT", "UPDATE", "DELETE", "REPLACE")
        cursor.rowcount = result["affected_row_count"] if changed else -1

    def commit(self):
        if self.in_transaction:
            self.execute("COMMIT")

    def rollback(self):
        if self.in_transaction:
            self.execute("ROLLBACK")

    def close(self):
        try:
            self.rollback()
        except sqlite3.Error:
            pass
        self.http.close()


def connect():
    return Connection(os.environ["TURSO_DATABASE_URL"],
                      os.environ["TURSO_AUTH_TOKEN"])
