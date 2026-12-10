from api.index import adk_database_url, asyncpg_database_url, split_telegram_text


def utf16_units(value: str) -> int:
    return len(value.encode("utf-16-le")) // 2


def test_split_telegram_text_respects_telegram_limit():
    text = ("Hello 🌍 " * 1200).strip()
    chunks = split_telegram_text(text)

    assert chunks
    assert "".join(chunks) == text
    assert all(utf16_units(chunk) <= 3900 for chunk in chunks)


def test_split_telegram_text_empty_input_has_fallback():
    assert split_telegram_text("") == ["I could not generate a response."]


def test_adk_database_url_converts_postgres_schemes():
    assert adk_database_url("postgres://user:pass@host/db") == (
        "postgresql+asyncpg://user:pass@host/db?ssl=require"
    )
    assert adk_database_url("postgresql://user:pass@host/db") == (
        "postgresql+asyncpg://user:pass@host/db?ssl=require"
    )


def test_adk_database_url_adds_tls_to_existing_asyncpg_url():
    url = "postgresql+asyncpg://user:pass@host/db"
    assert adk_database_url(url) == "postgresql+asyncpg://user:pass@host/db?ssl=require"


def test_neon_connection_options_are_normalized_for_asyncpg():
    url = "postgresql://user:pass@host/db?sslmode=require&channel_binding=require"
    assert asyncpg_database_url(url) == "postgresql://user:pass@host/db"
    assert adk_database_url(url) == (
        "postgresql+asyncpg://user:pass@host/db?ssl=require"
    )
