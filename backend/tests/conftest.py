import os

# main.py reads Settings() when it is imported, and Settings needs these three values.
# setdefault fills only the missing ones: a real .env or CI variables are not overwritten.
os.environ.setdefault("POSTGRES_DB", "test_db")
os.environ.setdefault("POSTGRES_USER", "test_user")
os.environ.setdefault("POSTGRES_PASSWORD", "test_password")
# Importing main.py also configures logging. INFO would make caplog catch the log lines of
# test setup in other tests, so the level stays at pytest's default (WARNING).
os.environ.setdefault("LOG_LEVEL", "WARNING")
# Tests must never send reports to a real tracker, even if .env holds a DSN
os.environ["SENTRY_DSN"] = ""
# Tests must never call a real model (it costs a limit and needs a network), even if .env holds a key
os.environ["NVIDIA_API_KEY"] = ""
