"""Atomic JSON store with a .bak backup.

Writes go to a temp file in the same directory, then os.replace() swaps it
in, so a crash mid-write can never leave a half-written data file. Before
each replace the previous good file is copied to <path>.bak; loading a
corrupt main file recovers from the backup.
"""
import json
import os
import shutil
import tempfile


def empty_data():
    return {"creators": [], "campaigns": [], "assignments": [],
            "next_ids": {"creator": 1, "campaign": 1, "assignment": 1}}


class Store:
    def __init__(self, path):
        self.path = str(path)
        self.data = self._load()

    def _load(self):
        if not os.path.exists(self.path):
            return empty_data()
        try:
            with open(self.path, encoding="utf-8") as fh:
                return self._normalise(json.load(fh))
        except (json.JSONDecodeError, UnicodeDecodeError):
            backup = self.path + ".bak"
            if os.path.exists(backup):
                with open(backup, encoding="utf-8") as fh:
                    return self._normalise(json.load(fh))
            raise ValueError(f"data file {self.path} is corrupt and no backup exists")

    @staticmethod
    def _normalise(data):
        base = empty_data()
        for key in base:
            if key in data:
                base[key] = data[key]
        for kind, plural in (("creator", "creators"), ("campaign", "campaigns"),
                             ("assignment", "assignments")):
            highest = max([r.get("id", 0) for r in base[plural]] or [0])
            base["next_ids"][kind] = max(base["next_ids"].get(kind, 1), highest + 1)
        return base

    def save(self):
        directory = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(directory, exist_ok=True)
        if os.path.exists(self.path):
            shutil.copyfile(self.path, self.path + ".bak")
        fd, tmp = tempfile.mkstemp(dir=directory, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(self.data, fh, indent=2, ensure_ascii=False)
                fh.write("\n")
            os.replace(tmp, self.path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

    # -- generic record helpers -------------------------------------------
    def add(self, kind, record):
        plural = kind + "s"
        record = dict(record)
        record["id"] = self.data["next_ids"][kind]
        self.data["next_ids"][kind] += 1
        self.data[plural].append(record)
        return record

    def get(self, kind, record_id):
        for record in self.data[kind + "s"]:
            if record["id"] == record_id:
                return record
        return None

    def find_creator(self, ref):
        """Look a creator up by numeric id or by handle (with/without @)."""
        ref = str(ref).strip()
        if ref.isdigit():
            found = self.get("creator", int(ref))
            if found:
                return found
        handle = ref.lstrip("@").lower()
        matches = [c for c in self.data["creators"] if c["handle"].lower() == handle]
        return matches[0] if len(matches) == 1 else None

    def remove(self, kind, record_id):
        plural = kind + "s"
        before = len(self.data[plural])
        self.data[plural] = [r for r in self.data[plural] if r["id"] != record_id]
        return len(self.data[plural]) < before
