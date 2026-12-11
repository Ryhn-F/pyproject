from dataclasses import dataclass
from pathlib import Path


@dataclass
class DuplicateFile:
    duplicate: Path
    original: Path
    size: int
    digest: str
