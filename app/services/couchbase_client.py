from datetime import timedelta

from acouchbase.cluster import Cluster
from couchbase.auth import PasswordAuthenticator
from couchbase.options import ClusterOptions

from app.config import settings


async def connect_couchbase() -> Cluster:
    if not all([
        settings.couchbase_connection_string,
        settings.couchbase_username,
        settings.couchbase_password,
    ]):
        raise ValueError("Couchbase connection settings are missing")

    cluster = Cluster(
        settings.couchbase_connection_string,
        ClusterOptions(
            PasswordAuthenticator(
                settings.couchbase_username,
                settings.couchbase_password,
            )
        ),
    )

    await cluster.wait_until_ready(timedelta(seconds=10))
    return cluster