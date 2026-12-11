import uuid
from pathlib import Path


class DiskFiles:
    # saves receipts in a folder with a random name, never the name the user sent

    def __init__(self, folder: str):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)

    def save(self, data: bytes) -> str:
        name = uuid.uuid4().hex
        (self.folder / name).write_bytes(data)
        return name

    def path(self, name: str) -> Path:
        return self.folder / name
