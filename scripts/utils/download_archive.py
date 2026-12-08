from pathlib import Path
from urllib.request import urlretrieve
from zipfile import ZipFile, is_zipfile

from tqdm import tqdm


def download_archive(url: str, archive_path: Path) -> None:
    if is_zipfile(archive_path):
        return

    archive_path.parent.mkdir(parents=True, exist_ok=True)
    archive_path.unlink(missing_ok=True)
    print(f"Downloading {archive_path.stem}...")

    with tqdm(
        unit="B",
        unit_scale=True,
        unit_divisor=1024,
        desc=archive_path.name,
    ) as progress:
        def progress_hook(block_num, block_size, total_size):
            if total_size > 0:
                progress.total = total_size

            progress.update(max(0, block_num * block_size - progress.n))

        try:
            urlretrieve(url, archive_path, reporthook=progress_hook)
        except Exception:
            archive_path.unlink(missing_ok=True)
            raise

    if not is_zipfile(archive_path):
        archive_path.unlink(missing_ok=True)
        raise RuntimeError("Downloaded file is not a valid ZIP archive")


def extract_archive(archive_path: Path, extract_dir: Path) -> None:
    print(f"Extracting {archive_path.stem}...")

    with ZipFile(archive_path) as archive:
        archive.extractall(extract_dir)

    print(f"Done: {extract_dir}")


def download_and_extract(url: str, archive_name: str, data_dir: Path) -> None:
    archive_path = data_dir / archive_name
    download_archive(url, archive_path)
    extract_archive(archive_path, data_dir / archive_path.stem)
