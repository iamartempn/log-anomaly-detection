# Скрипты

## Скачивание HDFS

Скрипты скачивают архивы [Loghub с Zenodo](https://zenodo.org/records/8196385)
и распаковывают их в `data/loghub/`. Если подходящий ZIP уже есть, скрипт
использует его.

Общая функция загрузки и распаковки находится в [utils/download_archive.py](utils/download_archive.py).

Из корня проекта запустите команду для нужной версии.

| Набор | Команда | ZIP в `data/loghub/` | Каталог в `data/loghub/` |
| --- | --- | --- | --- |
| HDFS_v1 | `python scripts/download_hdfs_v1.py` | `HDFS_v1.zip` | `HDFS_v1/` |
| HDFS_v2 | `python scripts/download_hdfs_v2.py` | `HDFS_v2.zip` | `HDFS_v2/` |
| HDFS_v3 TraceBench | `python scripts/download_hdfs_v3.py` | `HDFS_v3_TraceBench.zip` | `HDFS_v3_TraceBench/` |
