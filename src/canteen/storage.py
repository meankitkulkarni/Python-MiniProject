"""JSON file storage. Knows nothing about menus or orders."""
import copy
import json
import os
import tempfile
import threading
from pathlib import Path


class StorageError(Exception):
    """Raised when a data file cannot be read, parsed or written."""


class JsonStore:
    """Thread-safe JSON file reader/writer for one menu or order collection."""
    def __init__(self, path, initial: dict):
        """Set the file path, initial structure, and in-process reentrant lock."""
        self.path = Path(path)
        self._initial = initial
        # Re-entrant lock: services hold it across a read-modify-write cycle.
        # It only protects threads inside ONE process, not multiple processes.
        self.lock = threading.RLock()
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise StorageError(f"Cannot create data folder {self.path.parent}: {exc}") from exc

    def load(self) -> dict:
        """Load and validate JSON data, creating an initial file only when appropriate."""
        with self.lock:
            if not self.path.exists():
                return self._create_initial()
            try:
                text = self.path.read_text(encoding="utf-8")
            except OSError as exc:
                raise StorageError(f"Cannot read {self.path.name}: {exc}") from exc
            if not text.strip():  # empty file holds no records, so re-initialising loses nothing
                return self._create_initial()
            try:
                data = json.loads(text)
            except json.JSONDecodeError as exc:
                # Never overwrite a damaged file: it may still contain recoverable records.
                raise StorageError(
                    f"{self.path.name} is not valid JSON (line {exc.lineno}, col {exc.colno}). "
                    "The file was left untouched; fix it or restore a backup."
                ) from exc
            missing = [k for k in self._initial if not isinstance(data, dict) or k not in data]
            if missing:
                raise StorageError(f"{self.path.name} is missing required keys: {missing}.")
            return data

    def save(self, data: dict) -> None:
        """Atomically replace the JSON file with a temporary-file write."""
        with self.lock:
            tmp_name = None
            try:
                fd, tmp_name = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    json.dump(data, fh, indent=2)
                    fh.flush()
                    os.fsync(fh.fileno())
                os.replace(tmp_name, self.path)
            except (OSError, TypeError) as exc:
                if tmp_name and os.path.exists(tmp_name):
                    os.unlink(tmp_name)
                raise StorageError(f"Cannot write {self.path.name}: {exc}") from exc

    def _create_initial(self) -> dict:
        """Create a deep copy of the store's initial data and save it to disk."""
        data = copy.deepcopy(self._initial)
        self.save(data)
        return data
