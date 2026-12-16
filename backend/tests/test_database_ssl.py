"""The connection to PostgreSQL is encrypted unless the URL says otherwise,
and always uses the installed driver (psycopg2)."""
from app.database import postgres_connect_args, with_psycopg2_driver


def test_ssl_is_required_by_default():
    url = "postgresql://postgres.ref:pw@aws-1-eu-west-1.pooler.supabase.com:5432/postgres"
    assert postgres_connect_args(url) == {"sslmode": "require"}


def test_a_url_that_sets_sslmode_keeps_it():
    assert postgres_connect_args("postgresql://u:p@localhost/app?sslmode=disable") == {}
    assert postgres_connect_args("postgresql://u:p@db.example/app?sslrootcert=ca.pem&sslmode=verify-full") == {}


def test_postgres_urls_use_the_installed_driver():
    from sqlalchemy.engine import make_url

    for url in ("postgresql://u:p@db.example:5432/app", "postgres://u:p@db.example:5432/app"):
        fixed = with_psycopg2_driver(url)
        assert fixed == "postgresql+psycopg2://u:p@db.example:5432/app"
        assert make_url(fixed).get_dialect().driver == "psycopg2"


def test_other_urls_are_left_alone():
    for url in ("postgresql+psycopg2://u:p@h/app", "sqlite:///./ecobel_dev.db"):
        assert with_psycopg2_driver(url) == url
