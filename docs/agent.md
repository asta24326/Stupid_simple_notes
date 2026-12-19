# Notes assistant (LLM agent)

A question field in the browser and `POST /api/agent/ask`: the app finds the pieces of the project documents and the notes that are close in meaning to the question (RAG, see below), sends the question with them to a language model (LLM, a program that writes text) and returns the answer. The model makes one call and has no tools. The next version (the model calls tools in a loop with limits) is planned.

```
browser ──▶ Nginx ──▶ handler ──▶ AgentService ──▶ LlmClientInterface ──▶ NemotronClient ──HTTPS──▶ NVIDIA API
                        │              │                                        │
                   422 for a bad   metrics, log                       library errors become
                   question        (no text)                          our own LlmError
```

## Search by meaning (RAG)

RAG (Retrieval-Augmented Generation): before the model is asked, the app looks for the texts that fit the question and gives them to the model as a CONTEXT. The model then answers from them instead of from memory.

An **embedding** is a list of 1024 numbers that stands for the meaning of a text; texts with a similar meaning get close lists. The search takes the embedding of the question and asks the database (PostgreSQL with the extension **pgvector**) for the nearest ones by the cosine distance (0 is the same, 2 the opposite).

```
question ──▶ embedding of the question ──┬──▶ doc_chunks (README, docs/*.md) ──┐
                                          └──▶ notes.embedding (user notes) ───┤
                                                                               ▼
                    question + pieces that are close enough ──▶ model ──▶ answer
```

| Part | Where | What it does |
|---|---|---|
| Embedding model | `clients/llm/nemotron_embedding_client.py` | `nvidia/nemotron-3.5-embed-1b` (NVIDIA API, same key); makes 2048 numbers, the app keeps the first 1024 (`dimensions`); `input_type` is `passage` for stored texts and `query` for a question |
| Documents | `index_docs.py`, `services/chunking.py`, `services/docs_indexing_service.py` | the one-shot job `index-docs` (Compose) cuts `README.md` and `docs/*.md` by headings into pieces of at most 1200 characters and stores their embeddings in `doc_chunks`; a piece whose text did not change is not embedded again |
| Notes | `services/note_embedding_service.py` | a background job (every 10 s, `NOTES_EMBEDDING_INTERVAL_SECONDS`) embeds the notes that have none: a new note, or a note whose text was changed (the update sets `embedding` back to NULL). Saving a note never waits for the model and never fails because of it |
| Search | `repositories/db/doc_chunks_repository.py`, `note_embeddings_repository.py` | `ORDER BY embedding <=> query LIMIT n`, with HNSW indexes |
| Assembly | `services/agent_service.py` | 4 pieces of documents and 4 notes at most; a piece is used only if its distance is small enough (`MAX_DOC_DISTANCE` 0.82, `MAX_NOTE_DISTANCE` 0.70); a note is cut to 1500 characters |

**The limits are measured, not guessed.** On real questions a fitting piece had the distance 0.4 to 0.7 and an unrelated one 0.85 and more ("capital of France": 0.91 to 0.95). The numbers of this model lie close together, so the gap is narrow: a very loose question ("cooking" for a note about pasta) can fall outside the limit.

**If the search fails** (the embedding model is down, the database does not answer), the question is still answered, but without the context that failed; `agent.search_errors` counts it. Like the cache that falls back to the database, the search is a help, not a requirement.

**Two things the prompt had to learn.** Asked about notes that do not exist, the model listed 96 invented ones. Now the message always has a CONTEXT part (with "nothing was found for this question" when it is empty), and the system prompt says to name only notes that stand in the context. Asked for an exchange rate, the model gave a number; the prompt now limits it to the application and the notes.

**Safety of the context.** Notes are written by users, so a note can contain orders for the model. The prompt marks the CONTEXT as data and not instructions; this lowers the risk, it does not remove it (a model can still be talked into things). The assistant has no tools yet, so the worst result is a wrong text.

## What an agent is (and what this version is not yet)

An agent is a model plus tools plus a loop: the model answers either with text or with "call this tool"; our code runs the tool (the model never touches the database itself) and gives the result back, until the model answers with text. The loop lives inside **one HTTP request** and ends with the answer. This version has the model only: no tools, no loop. It sees the notes only through the search above (the pieces that were found are put into the question), it cannot ask for more or change anything.

## Layers

| Layer | File | Job |
|---|---|---|
| Handler | `handlers/agent_handler.py` | `POST /api/agent/ask`: validate the question, call the service, return `{"answer": ...}` |
| Schemas | `handlers/schemas.py` | `AskRequest` (strip spaces, 1 to 500 characters), `AnswerOut` |
| Service | `services/agent_service.py` | takes `AskQuery`, returns `Answer`; measures the call, counts it, logs the time; no HTTP knowledge |
| Contract | `clients/llm/llm_client_interface.py` | `ask_llm(question) -> str`; unlike cache and metrics it **raises**, because without an answer there is nothing to return |
| Client | `clients/llm/nemotron_client.py` | talks to the provider; turns every library error into `LlmTimeoutError` or `LlmUnavailableError` |
| Stand-in | `clients/llm/unconfigured_llm_client.py` | used when `NVIDIA_API_KEY` is empty: the app starts, the assistant answers `503` |
| Errors | `domain/errors.py`, `handlers/errors.py` | `LlmUnavailableError` → `503`, `LlmTimeoutError` → `504` |

Swapping the provider is a new class behind `LlmClientInterface` and a line in `main.py`; the service, the handler and the tests do not change. The first version used Gemini; it answered `503` ("high demand") on two of three test calls and was slower, so it was replaced.

## Provider

NVIDIA API Catalog, an OpenAI-compatible endpoint (`https://integrate.api.nvidia.com/v1`), model `nvidia/nemotron-3.5-lightning-30b-a3b` (30 billion parameters, 3 billion active per token, built for speed). The free endpoint is a **trial** (NVIDIA API Trial Terms): its limits are not published and are shown in the account.

| Decision | Why |
|---|---|
| thinking is off (`enable_thinking: False`) | measured: 1.4 s instead of 5 s for the same question, and no tokens spent on hidden reasoning |
| `max_tokens=1024` | an answer about notes is short; the model must not write endlessly |
| `max_retries=0` | the library repeats a failed call twice by default; with a 20 s timeout one question could hold a thread for 60 s. Retries are our decision |
| timeout 20 s (`LLM_TIMEOUT_SECONDS`), Nginx waits 30 s | our `504` must come before Nginx gives up |
| the client is created once in `main.py` | it keeps its own connections; `AgentService` has no state, so one instance serves all requests |
| the question is limited to 500 characters | a model costs tokens, and a request holds a thread while it waits |

**Privacy.** The trial endpoint may use what is sent to it. Use demo notes only. The question and the answer are never written to the log, to metrics or to the error tracker (a test checks the log); only the length of the time, the status and the type of the library error are.

## Protection from strangers

The route is open to everyone who knows the address, so three things limit the damage:

| Measure | Where | What it does |
|---|---|---|
| limit per visitor | `nginx/default.conf`, `limit_req_zone agent_ask` | about 6 questions per minute per IP address (a quick start of 4 more is allowed); more gets `429` and `{"detail": "Too many questions, try again in a minute"}`. Other routes are not limited |
| cost of one question | `AskRequest`, `NemotronClient` | at most 500 characters in, 1024 tokens out, 20 seconds of waiting |
| switch | `NVIDIA_API_KEY` | an empty key means the assistant answers `503` "not configured", the rest of the app works; the key is set on the server only for a demo |

There are no logins and no sessions, so the visitor is the IP address; people behind one shared address share the limit. The provider has its own limit too (the free trial endpoint); when it is reached the assistant answers `503`. A daily ceiling for all visitors (a counter in Redis) is not built yet.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `NVIDIA_API_KEY` | empty (assistant off, `503`) | key from build.nvidia.com; keep it only in `.env` |
| `LLM_MODEL` | `nvidia/nemotron-3.5-lightning-30b-a3b` | model name; the prefix `nvidia/` is part of it (without it: `404`) |
| `LLM_TIMEOUT_SECONDS` | `20` | how long to wait for the model before `504` |
| `EMBEDDING_MODEL` | `nvidia/nemotron-3.5-embed-1b` | the model that makes the embeddings |
| `NOTES_EMBEDDING_INTERVAL_SECONDS` | `10` | how often the background job looks for notes without an embedding |

## Answers

| Status | When |
|---|---|
| `200` | `{"answer": "..."}` |
| `422` | no `question`, empty, only spaces, longer than 500, not a string (`{"detail": "Invalid request data"}`); the model is not asked |
| `503` | the provider cannot answer (down, wrong key, limit used up) or no key is set; logged as `ERROR`, goes to the error tracker |
| `504` | no answer in 20 s; logged as `WARNING`, goes to the tracker with level warning |

## Metrics

| Name | Type | Meaning |
|---|---|---|
| `agent.questions` | counter | answered questions |
| `agent.errors` | counter | failed questions (`LlmError`) |
| `agent.duration` | timer | time of a successful call in ms |
| `agent.search_errors` | counter | a failed search for the context (the question was still answered) |
| `embeddings.notes` | counter | notes that got an embedding |
| `embeddings.errors` | counter | rounds of the background job that failed |

Two panels on the Grafana dashboard: questions per minute (answered and failed) and the answer time (p50, p95).

## Try it

```bash
# NVIDIA_API_KEY in .env, then:
docker compose up -d --build app nginx
curl -s -X POST localhost/api/agent/ask -H 'Content-Type: application/json' \
  -d '{"question": "What is Docker in one sentence?"}'
```

## Tests (no network, no tokens)

| File | What |
|---|---|
| `unit/test_agent_service.py` | answer and question pass through; metrics of a good answer and of an error; the error is raised again unchanged; no text in the log |
| `unit/test_nemotron_client.py` | the library client is replaced by a fake: the request (model, message, thinking off), timeout → `LlmTimeoutError`, other errors → `LlmUnavailableError`, an answer without text is a failure |
| `component/test_agent_handler.py` | statuses `200`, `422`, `503`, `504`, strip of spaces, the limit, log levels, and the real `main.app` without a key |

## Next (v1)

Read-only tools (list, get, search notes), a loop with limits (steps, time, size of a tool result), a tool result that is never trusted as instructions, and a decision about keeping the dialog state between requests.
