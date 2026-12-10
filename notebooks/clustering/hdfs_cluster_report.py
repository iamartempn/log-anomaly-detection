"""Подписи, статистика сессий и графики для кластеров HDFS."""

from html import escape

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from sklearn.decomposition import PCA
from sklearn.model_selection import train_test_split

from hdfs_clustering import (
    BGE_METHODS, CLASSICAL_METHODS, EMBEDDINGS_METHOD, METHODS, PCA_METHOD, QWEN_METHODS,
    TFIDF_METHOD, WORD2VEC_METHOD,
)

METHOD_LABELS = {
    TFIDF_METHOD: "TF-IDF",
    WORD2VEC_METHOD: "Word2Vec без сжатия",
    EMBEDDINGS_METHOD: "Qwen без сжатия",
    PCA_METHOD: "Qwen с PCA",
}
METHOD_FAMILIES = (
    dict.fromkeys(CLASSICAL_METHODS, "Классический")
    | dict.fromkeys(QWEN_METHODS, "Qwen")
    | dict.fromkeys(BGE_METHODS, "BGE")
)

TEMPLATE_NAMES = (
    "Начало приёма блока", "Выделение блока", "Работа PacketResponder",
    "Блок получен", "Добавление блока в метаданные", "Блок получен с указанием источника и назначения",
    "Блок передан", "Начало передачи нескольким узлам", "Копирование блока на несколько узлов",
    "Выдача блока", "Запрос репликации", "Начало передачи блока", "Проверка блока успешна",
    "Ошибка записи блока", "Ошибка PacketResponder", "Ошибка чтения потока при записи",
    "Удаление файла блока", "Получен пустой пакет", "Соединение сброшено при приёме блока",
    "Соединение сброшено при записи блока", "Повторная регистрация блока",
    "Тайм-аут чтения PacketResponder", "Ввод-вывод PacketResponder прерван",
    "Ошибка приёма блока", "Изменение смещения файла блока", "Ошибка записи в зеркало",
    "Ввод-вывод при приёме блока прерван", "Ввод-вывод при записи блока прерван",
    "Обрыв канала PacketResponder", "Запись в уже валидный блок",
    "Соединение сброшено при передаче блока", "Блок добавлен в список на удаление",
    "При удалении блок отсутствует в метаданных", "Блок зарегистрирован без связанного файла",
    "Исключение при выдаче блока", "Соединение PacketResponder сброшено",
    "Тайм-аут записи при приёме блока", "Тайм-аут записи блока", "Повторное открытие блока",
    "Блок без файла исключён из списка репликации", "Тайм-аут ожидающей репликации",
    "Исключение ввода-вывода при записи блока", "Канал PacketResponder закрыт",
    "Нет маршрута при передаче блока", "Попытка добавить существующий блок",
    "Обрыв канала при приёме блока", "Поток PacketResponder закрыт",
)


def describe_templates(templates):
    names = dict(enumerate(TEMPLATE_NAMES, 1))
    result = templates.rename(columns={
        "cluster_id": "Шаблон Drain3",
        "template": "Текст шаблона",
        "count": "Строк лога",
    })
    result.insert(1, "Название шаблона", result["Шаблон Drain3"].map(names))
    return result.sort_values("Шаблон Drain3")


def _cluster_memberships(events_path, assignments, block_index, methods):
    """Отметить, какие кластеры встречались в каждом размеченном блоке."""
    text_index = pd.Index(assignments["masked_message"])
    # Строка 0 хранит сообщения без кластера. Остальные строки сдвинуты на единицу.
    cluster_rows = {method: assignments[method].to_numpy(dtype=np.int32) + 1 for method in methods}
    memberships = {
        method: np.zeros((int(rows.max()) + 1, len(block_index)), dtype=bool)
        for method, rows in cluster_rows.items()
    }
    for chunk in pd.read_csv(events_path, usecols=["block_id", "masked_message"], chunksize=500_000):
        messages = text_index.get_indexer(chunk["masked_message"])
        blocks = block_index.get_indexer(chunk["block_id"])
        valid = (messages >= 0) & (blocks >= 0)
        message_rows = messages[valid]
        block_rows = blocks[valid]
        for method, matrix in memberships.items():
            matrix[cluster_rows[method][message_rows], block_rows] = True
    return memberships


def count_labeled_sessions(events_path, labels_path, assignments, *, methods=METHODS):
    """Выбрать кластеры на первой половине блоков и проверить их на второй."""
    labels = pd.read_csv(labels_path, index_col="BlockId")["Label"]
    anomalous_blocks = labels.eq("Anomaly").to_numpy()
    memberships = _cluster_memberships(events_path, assignments, labels.index, methods)
    discovery, evaluation = train_test_split(
        np.arange(len(labels)), test_size=0.5, random_state=42, stratify=anomalous_blocks,
    )
    discovery.sort()
    evaluation.sort()
    discovery_anomalies = discovery[anomalous_blocks[discovery]]
    evaluation_anomalies = anomalous_blocks[evaluation]
    counts = []
    comparison = []
    for method, matrix in memberships.items():
        cluster_ids = np.arange(len(matrix)) - 1
        counts.append(pd.DataFrame({
            "Метод": method,
            "Кластер": cluster_ids,
            "Размеченных блоков": matrix.sum(axis=1),
            "Аномальных блоков": matrix[:, anomalous_blocks].sum(axis=1),
        }))

        discovery_totals = matrix[:, discovery].sum(axis=1)
        discovery_anomaly_counts = matrix[:, discovery_anomalies].sum(axis=1)
        selected = anomaly_cluster_mask(cluster_ids, discovery_totals, discovery_anomaly_counts)
        # Учитываем блок один раз, даже если он встретился в нескольких кластерах.
        covered = matrix[selected].any(axis=0)[evaluation]
        n_covered = int(covered.sum())
        n_anomalous = int((covered & evaluation_anomalies).sum())
        comparison.append({
            "Метод": method,
            "Выбрано кластеров": int(selected.sum()),
            "Найдено аномальных": n_anomalous,
            "Затронуто нормальных": n_covered - n_anomalous,
            "Доля аномальных среди найденных, %": 100 * n_anomalous / n_covered if n_covered else np.nan,
            "Охват аномальных блоков, %": 100 * n_anomalous / evaluation_anomalies.sum(),
        })
    return pd.concat(counts, ignore_index=True), pd.DataFrame(comparison)


def describe_clusters(assignments, session_counts, *, methods=METHODS):
    """Добавить к каждому кластеру размеры, частые шаблоны и примеры сообщений."""
    profiles = []
    ordered = assignments.sort_values("count", ascending=False)
    for method in methods:
        for cluster, members in ordered.groupby(method, sort=True):
            top = members["cluster_id"].value_counts().head(3)
            composition = " · ".join(
                f"№{key} {TEMPLATE_NAMES[key - 1]} ({count / len(members):.1%})"
                for key, count in top.items()
            )
            name = "Без группы"
            if cluster != -1:
                name = f"№{cluster} · {TEMPLATE_NAMES[top.index[0] - 1]}"
            profiles.append({
                "Метод": method,
                "Кластер": cluster,
                "Название кластера": name,
                "Разных сообщений": len(members),
                "Строк лога": int(members["count"].sum()),
                "Основные шаблоны по числу разных текстов": composition,
                "Примеры сообщений": "\n".join(members["masked_message"].head(3)),
            })
    result = pd.DataFrame(profiles).merge(session_counts, how="left", on=["Метод", "Кластер"], validate="one_to_one")
    result["Доля аномальных блоков, %"] = (
        100 * result["Аномальных блоков"] / result["Размеченных блоков"].replace(0, np.nan)
    )
    return result


def summarize_clusters(events_path, labels_path, assignments, metrics):
    """Подготовить сравнительную таблицу и данные для графиков кластеров."""
    methods = tuple(metrics["Метод"])
    session_counts, block_metrics = count_labeled_sessions(
        events_path, labels_path, assignments, methods=methods,
    )
    profiles = describe_clusters(assignments, session_counts, methods=methods)
    comparison = metrics.assign(Подход=metrics["Метод"].map(METHOD_FAMILIES)).merge(
        block_metrics, on="Метод", validate="one_to_one",
    )
    return comparison, profiles


def profile_hover(profile):
    examples = "<br>".join(escape(text[:145]) for text in profile["Примеры сообщений"].splitlines()[:2])
    labeled = profile["Размеченных блоков"]
    block_summary = (
        f"Аномальных блоков: {profile['Аномальных блоков']:,} из {labeled:,} размеченных"
        if labeled else "Размеченных блоков: 0"
    )
    return (
        f"<b>{profile['Название кластера']}</b><br>"
        f"Уникальных сообщений: {profile['Разных сообщений']:,}<br>"
        f"Всего строк журнала: {profile['Строк лога']:,}<br>"
        f"{block_summary}<br>"
        f"Примеры сообщений:<br>{examples}"
    )


def metric_plots(metrics, assignments):
    charts = {
        "Кластеров": ("Найденные кластеры", "Количество кластеров"),
        "Строк без кластера": ("Строки, которые не попали в кластер", "Количество строк с учётом повторов"),
        "Сообщений без кластера": (
            "Количество уникальных логов, которые не попали в кластер", "Количество уникальных логов",
        ),
        "Найдено аномальных": ("Найденные аномальные блоки", "Количество блоков"),
        "Затронуто нормальных": ("Нормальные блоки с сообщениями в кластерах аномалий", "Количество блоков"),
    }
    outside_clusters = assignments[metrics["Метод"].tolist()].eq(-1)
    data = metrics.copy()
    data["Сообщений без кластера"] = data["Метод"].map(outside_clusters.sum())
    data["Строк без кластера"] = data["Метод"].map(outside_clusters.mul(assignments["count"], axis=0).sum())
    data["Метод"] = data["Метод"].replace(METHOD_LABELS)
    order = [METHOD_LABELS.get(method, method) for method in reversed(METHODS)]
    figures = []
    for column, (title, axis_label) in charts.items():
        figure = px.bar(
            data,
            x=column,
            y="Метод",
            color="Подход",
            labels={column: axis_label},
            title=title,
            template="plotly_white",
            category_orders={"Метод": order, "Подход": ["Классический", "Qwen", "BGE"]},
        )
        figure.update_layout(legend_title_text=None, yaxis_title=None, separators=", ")
        figure.update_xaxes(tickformat=",d")
        figures.append(figure)
    return figures


def anomaly_cluster_mask(cluster_ids, labeled, anomalous):
    return (cluster_ids >= 0) & (labeled >= 30) & (100 * anomalous >= 95 * labeled)


def strong_anomaly_link(profiles):
    return anomaly_cluster_mask(
        profiles["Кластер"], profiles["Размеченных блоков"], profiles["Аномальных блоков"],
    )


HIGHLIGHT_COLOR = "#bc233e"
HIGHLIGHT_LABEL = "Красные ромбы показывают группы с высокой долей аномальных блоков"


def _trace_button(label, index, trace_count, layout):
    visible = [i == index for i in range(trace_count)]
    return {"label": label, "method": "update", "args": [{"visible": visible}, layout]}


def _add_cluster_controls(figure, buttons, default):
    annotation = {
        "text": HIGHLIGHT_LABEL, "xref": "paper", "yref": "paper", "x": 0, "y": 1.05,
        "xanchor": "left", "showarrow": False, "font": {"color": HIGHLIGHT_COLOR},
    }
    menu = {"x": 0, "y": 1.24, "active": default, "buttons": buttons}
    figure.update_layout(
        template="plotly_white", margin={"t": 155}, annotations=[annotation], updatemenus=[menu],
    )


def _cluster_markers(highlighted, sizes):
    return {
        "size": sizes,
        "color": np.where(highlighted, HIGHLIGHT_COLOR, "#416899"),
        "symbol": np.where(highlighted, "diamond", "circle"),
    }


def cluster_sizes(profiles, *, methods=METHODS):
    """Показать размеры кластеров и переключение между сообщениями и строками."""
    figure = go.Figure()
    size_labels = {
        "Разных сообщений": ("уникальных сообщений", "Уникальных сообщений в группе"),
        "Строк лога": ("строк журнала", "Строк журнала в группе"),
    }
    choices = [(method, size) for method in methods for size in size_labels]
    default_method = PCA_METHOD if PCA_METHOD in methods else methods[0]
    default = choices.index((default_method, "Разных сообщений"))
    buttons = []
    clusters = profiles.loc[profiles["Кластер"].ne(-1)]
    for i, (method, size) in enumerate(choices):
        ordered = clusters.loc[clusters["Метод"].eq(method)].sort_values(size, ascending=False)
        highlighted = strong_anomaly_link(ordered)
        figure.add_scatter(
            x=np.arange(1, len(ordered) + 1), y=ordered[size],
            mode="lines+markers", visible=i == default,
            line={"color": "#a3b8d5", "width": 1},
            marker=_cluster_markers(highlighted, np.where(highlighted, 11, 5)),
            text=[profile_hover(row) for _, row in ordered.iterrows()],
            hovertemplate="%{text}<extra></extra>",
        )
        unit, axis_label = size_labels[size]
        method_label = METHOD_LABELS.get(method, method)
        buttons.append(_trace_button(
            f"{method_label} по числу {unit}", i, len(choices),
            {"title": f"Размеры групп по числу {unit}", "yaxis.title": axis_label},
        ))
    figure.update_layout(
        title="Размеры групп по числу уникальных сообщений",
        xaxis_title="Группы от самой большой к самой маленькой",
        yaxis={"title": "Уникальных сообщений в группе", "type": "log"},
    )
    _add_cluster_controls(figure, buttons, default)
    return figure


def _map_coordinates(assignments, embeddings):
    # Обучаем PCA на выборке, в которую попадают сообщения из каждого кластера.
    representatives = np.unique(np.concatenate([
        assignments.groupby(method).head(2).index.to_numpy() for method in METHODS
    ]))
    remaining = np.setdiff1d(np.arange(len(assignments)), representatives)
    random_count = max(0, min(len(remaining), 8000 - len(representatives)))
    random_rows = np.random.default_rng(42).choice(remaining, random_count, replace=False)
    sampled = np.sort(np.concatenate([representatives, random_rows]))
    projection = PCA(n_components=2, random_state=42).fit(embeddings[sampled])
    return pd.DataFrame(projection.transform(embeddings), columns=["x", "y"], index=assignments.index)


def cluster_map(assignments, embeddings, profiles):
    """Показать центры кластеров всех методов на одной проекции Qwen."""
    coords = _map_coordinates(assignments, embeddings)
    figure = go.Figure()
    profiles = profiles.assign(выделен=strong_anomaly_link(profiles))
    buttons = []
    default = METHODS.index(PCA_METHOD)
    for i, method in enumerate(METHODS):
        method_profiles = profiles.loc[profiles["Метод"].eq(method)].set_index("Кластер")
        centers = coords.groupby(assignments[method]).mean().join(method_profiles)
        centers = centers.loc[centers.index != -1].sort_values("выделен")
        method_label = METHOD_LABELS.get(method, method)
        title = f"Карта кластеров для {method_label}"
        buttons.append(_trace_button(method_label, i, len(METHODS), {"title": title}))
        highlighted = centers["выделен"]
        sizes = 6 + 4 * np.log10(centers["Разных сообщений"]) + 6 * highlighted
        figure.add_trace(go.Scattergl(
            x=centers["x"], y=centers["y"], mode="markers", visible=i == default,
            marker={**_cluster_markers(highlighted, sizes), "opacity": 0.88},
            text=[profile_hover(row) for _, row in centers.iterrows()],
            hovertemplate="%{text}<extra></extra>",
        ))
    figure.update_layout(
        title=f"Карта кластеров для {METHOD_LABELS[PCA_METHOD]}",
        xaxis_title="Координата 1 в проекции Qwen",
        yaxis_title="Координата 2 в проекции Qwen",
    )
    _add_cluster_controls(figure, buttons, default)
    return figure
