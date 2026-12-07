import hashlib
import os
from pathlib import Path

from models import DuplicateFile


def hash_file(path: Path) -> str:
    """Return the SHA-256 hash of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def find_duplicates(folder: Path) -> tuple[list[DuplicateFile], list[str]]:
    """Find files that have the same size and contents."""
    files_by_size: dict[int, list[Path]] = {}
    errors = []

    for current_folder, _, filenames in os.walk(folder, followlinks=False):
        for filename in filenames:
            path = Path(current_folder) / filename
            try:
                if path.is_symlink():
                    continue
                size = path.stat(follow_symlinks=False).st_size
                files_by_size.setdefault(size, []).append(path)
            except OSError as error:
                errors.append(f"{path}: {error}")

    duplicates = []
    for size, same_size_files in files_by_size.items():
        if len(same_size_files) < 2:
            continue

        files_by_hash: dict[str, list[Path]] = {}
        for path in same_size_files:
            try:
                digest = hash_file(path)
                files_by_hash.setdefault(digest, []).append(path)
            except OSError as error:
                errors.append(f"{path}: {error}")

        for digest, matching_files in files_by_hash.items():
            if len(matching_files) < 2:
                continue

            matching_files.sort(key=lambda path: str(path).casefold())
            original = matching_files[0]
            for duplicate in matching_files[1:]:
                duplicates.append(DuplicateFile(duplicate, original, size, digest))

    return duplicates, errors


def delete_duplicate(entry: DuplicateFile) -> None:
    """Delete the duplicate after confirming both files still match."""
    if hash_file(entry.original) != entry.digest:
        raise OSError("File yang dipertahankan sudah berubah.")
    if hash_file(entry.duplicate) != entry.digest:
        raise OSError("File duplikat sudah berubah.")
    entry.duplicate.unlink()
