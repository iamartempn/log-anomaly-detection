from pathlib import Path

from utils.download_archive import download_and_extract

download_and_extract(
    url="https://zenodo.org/records/8196385/files/HDFS_v3_TraceBench.zip?download=1",
    archive_name="HDFS_v3_TraceBench.zip",
    data_dir=Path(__file__).resolve().parents[1] / "data" / "loghub",
)
