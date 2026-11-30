import hashlib
from datetime import timedelta

from couchbase.options import UpsertOptions

from app.config import settings
from .couchbase_client import connect_couchbase
from . import model_client

_cluster = None


async def get_corpus_embeddings(texts):
    global _cluster

    if not settings.couchbase_connection_string:
        return await model_client.embed(texts)

    content = repr((settings.model_provider, settings.embedding_model, texts))
    key = "corpus::" + hashlib.sha256(
        content.encode("utf-8")
    ).hexdigest()

    collection = None

    try:
        if _cluster is None:
            _cluster = await connect_couchbase()

        collection = _cluster.bucket(
            settings.couchbase_bucket
        ).default_collection()

        result = await collection.get(key)
        print("Embedding cache HIT")
        return result.content_as[dict]["vectors"]

    except Exception:
        print("Embedding cache MISS or unavailable")

    vectors = await model_client.embed(texts)

    try:
        if collection is not None:
            await collection.upsert(
                key,
                {"vectors": vectors},
                UpsertOptions(expiry=timedelta(hours=24)),
            )
    except Exception:
        print("Embedding cache write unavailable")

    return vectors
