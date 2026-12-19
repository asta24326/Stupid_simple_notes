"""Constants of the application: limits shared by several layers and fixed names, formats and addresses.
Not settings: they do not change per environment (the settings that do are in settings.py)."""

import re
from pathlib import Path

# ----- Notes
# Longest text of one note
MAX_TEXT_LENGTH = 10000

# Page size of the notes list: used when the client sends no limit, and the largest allowed value
DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 100

# Upper limit of ids in one batch request, so one call cannot hold the database too long
MAX_BATCH_SIZE = 100

# ----- Assistant
# Upper limit of a question: a model costs tokens, and a request holds a thread while it waits
MAX_QUESTION_LENGTH = 500

# Address of the model provider (OpenAI-compatible API of NVIDIA)
NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"

# Length of an embedding (a list of numbers that stands for the meaning of a text). The database column
# vector(1024) in the migration 0003 must have the same number
EMBEDDING_DIMENSIONS = 1024

# How many pieces of the documents and how many notes the assistant gets as context for one question
DOC_CHUNKS_PER_QUESTION = 4
NOTES_PER_QUESTION = 4

# A found piece is used only if it is close enough in meaning (cosine distance: smaller is closer);
# measured on real questions: a fitting piece is at 0.4 to 0.7, an unrelated one from 0.85 (distances of this
# model are close together, so the limit sits in a narrow gap). A question about the project is vaguer,
# so its limit is looser
MAX_DOC_DISTANCE = 0.82
MAX_NOTE_DISTANCE = 0.70

# How many titles of the latest notes the assistant gets in the overview of the notes
NOTES_OVERVIEW_SIZE = 10

# A note can be long (up to MAX_TEXT_LENGTH); the model gets only the beginning, so one note cannot fill the context
MAX_NOTE_CHARACTERS_IN_CONTEXT = 1500

# Enough for an answer about notes; the model must not write endlessly
MAX_ANSWER_TOKENS = 1024

# ----- Request id and logging
# Name of the header that carries the request id
REQUEST_ID_HEADER = "X-Request-Id"

# Letters, digits, "_" and "-", from 1 to 64 characters: nothing that could forge a log line
SAFE_REQUEST_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,64}")

# One log line: time, level, request id, logger name, message
LOG_FORMAT = "%(asctime)s %(levelname)s [request_id:%(request_id)s] %(name)s: %(message)s"

# ----- Metrics and error tracking
# The method comes from the client, so only these names may become part of a metric name
KNOWN_METHODS = {"GET", "POST", "PUT", "DELETE"}

# Headers that are safe to keep in an error report; every other header is removed
SAFE_HEADERS = {"user-agent", "content-type", "content-length", "x-request-id"}

# ----- Database
# Seconds to connect for the health check. The healthcheck in Docker Compose waits for 3 seconds,
# so we must answer faster, otherwise Compose sees a timeout instead of our handled 503
CONNECT_TIMEOUT_SECONDS = 2

# Folder with the numbered .sql files, in the repository root next to db/init.sql;
# __file__ is this file, parents[3] goes three folders up from backend/app/config, to the repository root
MIGRATIONS_DIRECTORY = Path(__file__).resolve().parents[3] / "db" / "migrations"
