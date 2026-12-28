import os
import sqlite3
import unittest
from dotenv import load_dotenv
from turso_db import connect

load_dotenv()


@unittest.skipUnless(os.getenv("TURSO_DATABASE_URL"), "Turso not configured")
class TursoTests(unittest.TestCase):
    def setUp(self):
        self.db = connect()
        self.db.execute("DROP TABLE IF EXISTS adapter_test")
        self.db.execute("CREATE TABLE adapter_test "
                        "(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE)")

    def tearDown(self):
        self.db.rollback()
        self.db.execute("DROP TABLE adapter_test")
        self.db.close()

    def add(self, name):
        return self.db.execute("INSERT INTO adapter_test (name) VALUES (?)", (name,))

    def count(self):
        other = connect()
        total = other.execute("SELECT COUNT(*) FROM adapter_test").fetchone()[0]
        other.close()
        return total

    def test_save_and_read(self):
        cursor = self.add("a")
        self.db.commit()
        self.assertEqual(cursor.lastrowid, 1)
        row = self.db.execute("SELECT * FROM adapter_test").fetchone()
        self.assertEqual(row["name"], "a")
        self.assertEqual(dict(row), {"id": 1, "name": "a"})

    def test_rollback(self):
        self.add("a")
        self.db.rollback()
        self.assertEqual(self.count(), 0)

    def test_duplicate(self):
        self.add("a")
        self.db.commit()
        with self.assertRaises(sqlite3.IntegrityError):
            self.add("a")

    def test_begin_immediate(self):
        self.db.execute("BEGIN IMMEDIATE")
        self.add("a")
        self.db.commit()
        self.assertEqual(self.count(), 1)

    def test_rowcount(self):
        self.add("a")
        self.db.commit()
        cursor = self.db.execute("UPDATE adapter_test SET name = ?", ("b",))
        self.db.commit()
        self.assertEqual(cursor.rowcount, 1)
