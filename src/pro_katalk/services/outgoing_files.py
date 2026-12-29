"""Files as they leave: a type KakaoTalk refuses goes as a zip of the same name, made in our own folder."""

import hashlib
import shutil
import tempfile
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.pro_katalk_paths import resolve_work_folder

# Only types seen refused by KakaoTalk (macOS 0.38.3); others are answered with file_type_not_supported
SUFFIXES_ZIPPED_BEFORE_SENDING = (".apk",)
ZIP_WORK_FOLDER = "zipped_files"
# A zip whose upload was never confirmed is removed by a later send after this long
LEFTOVER_ZIP_KEEP_SECONDS = 24 * 3600
# Fixed, so the same content always gives the same zip bytes and the confirmation can be tied to them
ZIP_ENTRY_DATE = (1980, 1, 1, 0, 0, 0)
ZIP_ENTRY_PERMISSIONS = 0o644 << 16
COPY_CHUNK_BYTES = 1024 * 1024


@dataclass(frozen=True)
class OutgoingFile:
    original_path: str
    # The zip for a zipped file, otherwise the original
    send_path: str
    zip_digest: str | None = None

    def confirmation_mark(self) -> list:
        """What a yes stands for: the zip's content, or path, size and change time of an unzipped file"""
        if self.zip_digest:
            return [self.original_path, "zip", self.zip_digest]
        stat = Path(self.send_path).stat()
        return [self.send_path, stat.st_size, stat.st_mtime_ns]


class OutgoingFiles:
    def __init__(self, files: list[OutgoingFile]):
        self.files = files
        # Set while KakaoTalk may still be reading the zips
        self.is_upload_pending = False
        # Handed over, but of a type KakaoTalk may refuse without the screen showing it
        self.unproven_paths: list[str] = []

    @property
    def send_paths(self) -> list[str]:
        return [file.send_path for file in self.files]

    @property
    def zipped(self) -> list[dict]:
        return [{"file": file.original_path, "sent_as": Path(file.send_path).name} for file in self.files if file.zip_digest]

    def discard_zips(self) -> None:
        """Only the folders made here; kept while an upload is not confirmed finished"""
        if self.is_upload_pending:
            return
        for file in self.files:
            if file.zip_digest:
                shutil.rmtree(Path(file.send_path).parent, ignore_errors=True)


def _remove_leftover_zips(work_folder: Path) -> None:
    for folder in work_folder.iterdir():
        if folder.is_dir() and time.time() - folder.stat().st_mtime > LEFTOVER_ZIP_KEEP_SECONDS:
            shutil.rmtree(folder, ignore_errors=True)


def _take_zip_name(source: Path, taken_names: set[str]) -> str:
    """a.zip > a.txt.zip > a.txt (2).zip, so the receiver can tell the files of one send apart"""
    candidates = [f"{source.stem}.zip", f"{source.name}.zip"]
    number = 2
    name = next((candidate for candidate in candidates if candidate.lower() not in taken_names), None)
    while name is None:
        candidate = f"{source.name} ({number}).zip"
        name = candidate if candidate.lower() not in taken_names else None
        number += 1
    taken_names.add(name.lower())
    return name


def _zip_file(source: Path, zip_name: str, work_folder: Path) -> OutgoingFile:
    """One file > one zip holding it under its own name, stored without recompression. No half-made folder stays"""
    folder = Path(tempfile.mkdtemp(dir=work_folder))
    zip_path = folder / zip_name
    is_made = False
    try:
        entry = zipfile.ZipInfo(source.name, date_time=ZIP_ENTRY_DATE)
        entry.external_attr = ZIP_ENTRY_PERMISSIONS
        entry.file_size = source.stat().st_size
        with zipfile.ZipFile(zip_path, "w") as archive, source.open("rb") as reader, archive.open(entry, "w") as writer:
            shutil.copyfileobj(reader, writer, COPY_CHUNK_BYTES)
        with zip_path.open("rb") as written:
            digest = hashlib.file_digest(written, "sha256").hexdigest()
        is_made = True
    finally:
        if not is_made:
            shutil.rmtree(folder, ignore_errors=True)
    return OutgoingFile(str(source), str(zip_path), digest)


def prepare_outgoing_files(file_paths: list[str], should_zip_refused: bool, is_every_file_zipped: bool) -> OutgoingFiles:
    """Refused type (setting on) or --zip > zip; everything else leaves unchanged"""
    if not file_paths:
        return OutgoingFiles([])
    zipped_paths = {
        path for path in file_paths
        if is_every_file_zipped or (should_zip_refused and Path(path).suffix.lower() in SUFFIXES_ZIPPED_BEFORE_SENDING)
    }
    taken_names = {Path(path).name.lower() for path in file_paths if path not in zipped_paths}
    files: list[OutgoingFile] = []
    is_prepared = False
    try:
        work_folder = resolve_work_folder(ZIP_WORK_FOLDER)
        work_folder.mkdir(parents=True, exist_ok=True)
        _remove_leftover_zips(work_folder)
        for path in file_paths:
            if path in zipped_paths:
                files.append(_zip_file(Path(path), _take_zip_name(Path(path), taken_names), work_folder))
            else:
                files.append(OutgoingFile(path, path))
        is_prepared = True
    except OSError as error:
        raise ProKaTalkError(
            "zip_not_made",
            f"A file could not be zipped ({error.strerror or type(error).__name__}); nothing was sent",
            ["Check that the file can be read and that the disk has free space, then run again"],
        ) from error
    finally:
        if not is_prepared:
            OutgoingFiles(files).discard_zips()
    return OutgoingFiles(files)
