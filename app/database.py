import os
import logging
from contextlib import closing
from threading import Lock

import psycopg2


logger = logging.getLogger(__name__)

_TABLE_INITIALIZED = False
_TABLE_LOCK = Lock()


def initialize_chat_history_table():
    """
    Create the archive table once per application process.
    The database is used only for permanent storage.
    """

    global _TABLE_INITIALIZED

    if _TABLE_INITIALIZED:
        return

    database_url = os.getenv("DATABASE_URL")

    if not database_url:
        raise RuntimeError("DATABASE_URL is not configured.")

    with _TABLE_LOCK:
        if _TABLE_INITIALIZED:
            return

        with closing(
            psycopg2.connect(
                database_url,
                connect_timeout=10,
            )
        ) as connection:

            with connection:
                with connection.cursor() as cursor:

                    cursor.execute("""
                        CREATE TABLE IF NOT EXISTS chat_history (
                            id BIGSERIAL PRIMARY KEY,
                            session_id VARCHAR(36) NOT NULL,
                            question TEXT NOT NULL,
                            answer TEXT,
                            status VARCHAR(20) NOT NULL
                                CHECK (
                                    status IN (
                                        'success',
                                        'blocked',
                                        'failed'
                                    )
                                ),
                            created_at TIMESTAMPTZ NOT NULL
                                DEFAULT CURRENT_TIMESTAMP
                        );
                    """)

                    cursor.execute("""
                        CREATE INDEX IF NOT EXISTS
                        idx_chat_history_session_created
                        ON chat_history (
                            session_id,
                            created_at DESC
                        );
                    """)

        _TABLE_INITIALIZED = True
        logger.info("Chat archive database initialized.")


def save_chat_entry(session_id, question, answer, status):
    """
    Save one question and its answer to permanent storage.

    This function does not retrieve history or provide
    database records to the AI model.
    """

    if status not in ("success", "blocked", "failed"):
        raise ValueError("Invalid chat archive status.")

    initialize_chat_history_table()

    database_url = os.getenv("DATABASE_URL")

    with closing(
        psycopg2.connect(
            database_url,
            connect_timeout=10,
        )
    ) as connection:

        with connection:
            with connection.cursor() as cursor:

                cursor.execute(
                    """
                    INSERT INTO chat_history (
                        session_id,
                        question,
                        answer,
                        status
                    )
                    VALUES (%s, %s, %s, %s);
                    """,
                    (
                        str(session_id),
                        question,
                        answer,
                        status,
                    ),
                )