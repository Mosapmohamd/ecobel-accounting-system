"""The connection to PostgreSQL is encrypted unless the URL says otherwise."""
from app.database import postgres_connect_args


def test_ssl_is_required_by_default():
    url = "postgresql://postgres.ref:pw@aws-1-eu-west-1.pooler.supabase.com:5432/postgres"
    assert postgres_connect_args(url) == {"sslmode": "require"}


def test_a_url_that_sets_sslmode_keeps_it():
    assert postgres_connect_args("postgresql://u:p@localhost/app?sslmode=disable") == {}
    assert postgres_connect_args("postgresql://u:p@db.example/app?sslrootcert=ca.pem&sslmode=verify-full") == {}
