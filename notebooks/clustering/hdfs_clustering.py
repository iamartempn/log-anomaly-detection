"""Подготовка текстов и эмбеддингов для сравнения HDBSCAN."""

import hashlib
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import perf_counter
from zlib import crc32

import numpy as np
import pandas as pd
from dotenv import dotenv_values
from gensim.models import Word2Vec
from openai import AsyncOpenAI, DefaultAsyncHttpxClient
from pynndescent import NNDescent
from scipy.sparse import csr_matrix, issparse
from scipy.sparse.csgraph import connected_components, minimum_spanning_tree
from sklearn.cluster import HDBSCAN
from sklearn.decomposition import PCA
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import pairwise_distances, silhouette_score
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import normalize


TFIDF_METHOD = "По словам (TF-IDF)"
TFIDF_PCA_METHOD = "TF-IDF с PCA"
WORD2VEC_METHOD = "Word2Vec"
WORD2VEC_PCA_METHOD = "Word2Vec с PCA"
EMBEDDINGS_METHOD = "По эмбеддингам"
PCA_METHOD = "Эмбеддинги с PCA"
BGE_METHOD = "BGE без сжатия"
BGE_PCA_METHOD = "BGE с PCA"
BGE_MODEL = "BAAI/bge-small-en-v1.5"
BGE_REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
TFIDF_METHODS = (TFIDF_METHOD, TFIDF_PCA_METHOD)
WORD2VEC_METHODS = (WORD2VEC_METHOD, WORD2VEC_PCA_METHOD)
CLASSICAL_METHODS = TFIDF_METHODS + WORD2VEC_METHODS
QWEN_METHODS = (EMBEDDINGS_METHOD, PCA_METHOD)
BGE_METHODS = (BGE_METHOD, BGE_PCA_METHOD)
MODERN_METHODS = QWEN_METHODS + BGE_METHODS
METHODS = CLASSICAL_METHODS + MODERN_METHODS


def load_messages(events_path: Path) -> pd.DataFrame:
    """Собрать уникальные сообщения и посчитать их повторы во всём журнале."""
    columns = ["cluster_id", "masked_message"]
    chunks = pd.read_csv(events_path, usecols=columns, chunksize=500_000)
    counts = pd.concat(chunk.value_counts(columns) for chunk in chunks)
    totals = counts.groupby(level=[0, 1]).sum()
    return totals.rename("count").reset_index()


def word2vec_vectors(texts):
    """Обучить Word2Vec на журнале и усреднить векторы слов в каждом сообщении."""
    tokenize = TfidfVectorizer().build_analyzer()
    sentences = [tokenize(text) for text in texts]
    model = Word2Vec(
        sentences=sentences, vector_size=64, window=5, min_count=1, sg=1,
        epochs=10, workers=1, seed=42, hashfxn=lambda word: crc32(word.encode("utf-8")),
    )
    vectors = np.zeros((len(sentences), model.vector_size), dtype=np.float32)
    for row, sentence in enumerate(sentences):
        if sentence:
            vectors[row] = model.wv[sentence].mean(axis=0)
    return normalize(vectors, copy=False)


def _embedding_key(messages, *model_settings):
    text_hashes = pd.util.hash_pandas_object(messages, index=False)
    settings = "".join(model_settings).encode()
    digest = hashlib.sha256(text_hashes.to_numpy().tobytes() + settings)
    return digest.hexdigest()[:16]


async def _fetch_embeddings(client, model, texts, offset):
    response = await client.embeddings.create(model=model, input=texts)
    ordered = sorted(response.data, key=lambda item: item.index)
    if [item.index for item in ordered] != list(range(len(texts))):
        raise ValueError(f"Эмбеддер вернул неполный пакет с позиции {offset}.")

    vectors = np.asarray([item.embedding for item in ordered], dtype=np.float32)
    if not np.isfinite(vectors).all() or not np.any(vectors, axis=1).all():
        raise ValueError("Эмбеддер вернул пустой или нечисловой вектор.")
    return normalize(vectors, copy=False)


async def embed_messages(root: Path, messages: pd.Series, work_dir: Path):
    """Получить векторы Qwen, продолжив расчёт с последнего сохранённого пакета."""
    config = dotenv_values(root / ".env")
    model = config["EMBED_MODEL"]
    base_url = config["EMBED_BASE_URL"]
    signature = _embedding_key(messages, model, base_url)
    cache = work_dir / f"embeddings_{signature}.npy"
    if cache.exists():
        return np.load(cache, mmap_mode="r")

    pending = cache.with_suffix(".partial.npy")
    vectors = np.load(pending, mmap_mode="r+") if pending.exists() else None
    if vectors is None:
        missing_rows = np.arange(len(messages))
    else:
        missing_rows = np.flatnonzero(~np.any(vectors, axis=1))

    if len(missing_rows):
        async with AsyncOpenAI(
            base_url=base_url,
            api_key=config["EMBED_API_KEY"],
            http_client=DefaultAsyncHttpxClient(trust_env=False),
            timeout=90,
        ) as client:
            for start in range(0, len(missing_rows), 64):
                rows = missing_rows[start:start + 64]
                batch = await _fetch_embeddings(client, model, messages.iloc[rows].tolist(), start)
                if vectors is None:
                    vectors = np.lib.format.open_memmap(
                        pending, mode="w+", dtype=np.float32, shape=(len(messages), batch.shape[1])
                    )
                vectors[rows] = batch
                if (start + 64) % 4096 == 0:
                    vectors.flush()
                    print(f"Получено {start + 64:,} из {len(missing_rows):,} новых векторов", flush=True)
    if vectors is None:
        raise ValueError("Выборка текстов пуста.")
    vectors.flush()
    pending.replace(cache)
    return np.load(cache, mmap_mode="r")


def embed_bge_messages(messages: pd.Series, work_dir: Path):
    """Загрузить сохранённые векторы BGE или посчитать их локально."""
    signature = _embedding_key(messages, BGE_REVISION)
    cache = work_dir / f"bge_embeddings_{signature}.npy"
    if cache.exists():
        return np.load(cache, mmap_mode="r")

    vectors = _run_bge(messages, work_dir / "bge_model")
    with NamedTemporaryFile(dir=work_dir, suffix=".npy", delete=False) as pending:
        np.save(pending, vectors)
    Path(pending.name).replace(cache)
    return np.load(cache, mmap_mode="r")


def _run_bge(messages, model_dir):
    from huggingface_hub import hf_hub_download
    from onnxruntime import InferenceSession, SessionOptions
    from tokenizers import Tokenizer

    model = model_dir / "onnx/model.onnx"
    tokenizer_file = model_dir / "tokenizer.json"
    for file in (model, tokenizer_file):
        if not file.exists():
            hf_hub_download(
                BGE_MODEL, file.relative_to(model_dir).as_posix(), revision=BGE_REVISION, local_dir=model_dir,
            )
    print(f"Получаем эмбеддинги {BGE_MODEL}", flush=True)
    tokenizer = Tokenizer.from_file(str(tokenizer_file))
    tokenizer.enable_truncation(max_length=512)
    tokenizer.no_padding()
    tokens = tokenizer.encode_batch_fast(messages.tolist())

    options = SessionOptions()
    options.intra_op_num_threads = 8
    session = InferenceSession(str(model), sess_options=options, providers=["CPUExecutionProvider"])
    vectors = np.empty((len(messages), 384), dtype=np.float32)
    # Сообщения похожей длины обрабатываем вместе. Так в пакете меньше пустых токенов.
    order = sorted(range(len(tokens)), key=lambda row: len(tokens[row].ids))
    for start in range(0, len(order), 128):
        rows = order[start:start + 128]
        batch = [tokens[row] for row in rows]
        width = len(batch[-1].ids)
        for item in batch:
            item.pad(width, pad_id=0, pad_token="[PAD]")
        inputs = {
            "input_ids": np.asarray([item.ids for item in batch], dtype=np.int64),
            "attention_mask": np.asarray([item.attention_mask for item in batch], dtype=np.int64),
            "token_type_ids": np.asarray([item.type_ids for item in batch], dtype=np.int64),
        }
        # У BGE вектор сообщения берётся из первого токена [CLS].
        hidden_states = session.run(["last_hidden_state"], inputs)[0]
        vectors[rows] = normalize(hidden_states[:, 0, :])
    return vectors


def nearest_neighbors(vectors, count):
    """Найти соседей и вернуть их индексы и расстояния до них."""
    dense = not issparse(vectors)
    if dense and vectors.shape[1] <= 32:
        nearest = NearestNeighbors(n_neighbors=count, n_jobs=4).fit(vectors)
        distances, indices = nearest.kneighbors(vectors)
        return indices, distances

    use_projection = dense and vectors.shape[1] > 64
    search_vectors = vectors
    if use_projection:
        projection = PCA(n_components=64, random_state=42, iterated_power=2)
        search_vectors = projection.fit_transform(vectors)

    index = NNDescent(search_vectors, n_neighbors=count, random_state=42, n_jobs=4)
    indices, distances = index.neighbor_graph
    if not use_projection:
        return indices, distances

    # Проекция нужна только для поиска кандидатов. Расстояния считаем по исходным векторам.
    for start in range(0, len(vectors), 128):
        batch = slice(start, start + 128)
        delta = vectors[batch, None] - vectors[indices[batch]]
        distances[batch] = np.linalg.norm(delta, axis=2)

    order = np.argsort(distances, axis=1)
    return np.take_along_axis(indices, order, axis=1), np.take_along_axis(distances, order, axis=1)


def neighbor_graph(vectors, indices, distances):
    """Построить симметричный граф расстояний для HDBSCAN."""
    n_points, n_neighbors = indices.shape
    if (indices < 0).any():
        raise ValueError("Поиск соседей вернул неполные строки.")
    rows = np.repeat(np.arange(n_points), n_neighbors)
    graph = csr_matrix(
        (np.maximum(distances.ravel(), 1e-8), (rows, indices.ravel())),
        shape=(n_points, n_points),
    )
    graph = graph.maximum(graph.T)
    component_count, component_ids = connected_components(graph, directed=False)
    if component_count > 1:
        bridges = _component_bridges(vectors, distances, component_ids, component_count, graph.shape)
        graph = graph.maximum(bridges).maximum(bridges.T)
    return graph, component_count


def _component_bridges(vectors, distances, component_ids, component_count, shape):
    """Соединить части графа кратчайшими рёбрами между выбранными точками."""
    rng = np.random.default_rng(42)
    samples = []
    sample_rows = []
    start = 0
    for component in range(component_count):
        members = np.flatnonzero(component_ids == component)
        if len(members) > 24:
            # Берём точки на границе плотности и случайные точки внутри компоненты.
            boundary = members[np.argsort(distances[members, -1])[-12:]]
            members = np.union1d(boundary, rng.choice(members, 12, replace=False))
        end = start + len(members)
        samples.append(members)
        sample_rows.append(np.arange(start, end))
        start = end

    sample_ids = np.concatenate(samples)
    sample_distances = pairwise_distances(vectors[sample_ids])
    sample_components = component_ids[sample_ids]
    component_distances = np.full((component_count, component_count), np.inf)
    component_pairs = sample_components[:, None], sample_components[None, :]
    np.minimum.at(component_distances, component_pairs, sample_distances)

    # Остовное дерево соединяет компоненты с минимальной суммой расстояний.
    tree = minimum_spanning_tree(np.maximum(component_distances, 1e-8)).tocoo()
    endpoints = []
    for source, target in zip(tree.row, tree.col):
        source_rows = sample_rows[source]
        target_rows = sample_rows[target]
        candidates = sample_distances[np.ix_(source_rows, target_rows)]
        row, column = np.unravel_index(candidates.argmin(), candidates.shape)
        endpoints.append((sample_ids[source_rows[row]], sample_ids[target_rows[column]]))
    rows, columns = np.asarray(endpoints).T
    return csr_matrix((tree.data, (rows, columns)), shape=shape)


def _cluster_metrics(method, labels, vectors, counts, component_count):
    """Посчитать число кластеров и долю сообщений без кластера. Силуэт считаем на выборке."""
    outside = labels == -1
    members = np.flatnonzero(~outside)
    sampled = np.random.default_rng(42).choice(members, min(2500, len(members)), replace=False)
    sampled_label_count = np.unique(labels[sampled]).size
    silhouette = np.nan
    if 2 <= sampled_label_count < len(sampled):
        silhouette = silhouette_score(vectors[sampled], labels[sampled])

    return {
        "Метод": method,
        "Кластеров": np.unique(labels[members]).size,
        "Тексты без группы, %": 100 * outside.mean(),
        "Строки без группы, %": 100 * counts[outside].sum() / counts.sum(),
        "Разделённость групп": silhouette,
        "Частей графа до соединения": component_count,
    }


def cluster_messages(sample, embeddings=None, *, bge_embeddings=None, methods=METHODS, k=128):
    """Подготовить признаки, при необходимости применить PCA и запустить HDBSCAN."""
    methods = tuple(methods)
    if unknown_methods := set(methods).difference(METHODS):
        raise ValueError(f"Неизвестные методы: {sorted(unknown_methods)}")
    embedding_inputs = dict.fromkeys(QWEN_METHODS, embeddings) | dict.fromkeys(BGE_METHODS, bge_embeddings)
    missing = [
        method for method in methods
        if method in embedding_inputs and embedding_inputs[method] is None
    ]
    if missing:
        raise ValueError(f"Передайте эмбеддинги для методов: {', '.join(missing)}")
    texts = sample["masked_message"]
    assignments = sample.copy()
    metrics = []
    tfidf_vectors = None
    word_vectors = None
    for method in methods:
        started = perf_counter()
        print(f"Считаем {method}", flush=True)
        if method in TFIDF_METHODS:
            if tfidf_vectors is None:
                tfidf_vectors = TfidfVectorizer(ngram_range=(1, 2), dtype=np.float32).fit_transform(texts)
            vectors = tfidf_vectors
        elif method in WORD2VEC_METHODS:
            if word_vectors is None:
                word_vectors = word2vec_vectors(texts)
            vectors = word_vectors
        else:
            vectors = embedding_inputs[method]

        if method in (TFIDF_PCA_METHOD, WORD2VEC_PCA_METHOD, PCA_METHOD, BGE_PCA_METHOD):
            solver = "arpack" if issparse(vectors) else "auto"
            vectors = PCA(n_components=15, svd_solver=solver, random_state=42).fit_transform(vectors)
        indices, distances = nearest_neighbors(vectors, k)
        graph, component_count = neighbor_graph(vectors, indices, distances)
        model = HDBSCAN(min_cluster_size=10, min_samples=5, metric="precomputed", copy=False)
        labels = model.fit_predict(graph)
        assignments[method] = labels

        row = _cluster_metrics(method, labels, vectors, sample["count"], component_count)
        metrics.append(row)
        unassigned = int((labels == -1).sum())
        print(
            f"Кластеров {row['Кластеров']}, сообщений без кластера {unassigned}, "
            f"время {perf_counter() - started:.1f} с",
            flush=True,
        )
    return assignments, pd.DataFrame(metrics)
