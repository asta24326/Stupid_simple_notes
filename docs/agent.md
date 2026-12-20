# Notes assistant (LLM agent)

A question field in the browser and `POST /api/agent/ask`. The assistant is an **agent**: a language model (LLM, a program that writes text) that can ask our code to run tools, in a loop with limits. Questions about the project are answered from pieces of the documents that the app finds before the loop (RAG, see below); questions about the notes are answered through the tools (search, read, list) that the model calls itself. The model can also **offer** a note, but only the user can save it: no tool writes.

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
question ──▶ embedding of the question ──▶ doc_chunks (README, docs/*.md)
                                                   │ pieces that are close enough
                                                   ▼
                          question + pieces ──▶ the loop of the agent (see below)
```

The same search is used by the tool `search_notes`, over `notes.embedding` instead of `doc_chunks`.

| Part | Where | What it does |
|---|---|---|
| Embedding model | `clients/llm/nemotron_embedding_client.py` | `nvidia/nemotron-3.5-embed-1b` (NVIDIA API, same key); makes 2048 numbers, the app keeps the first 1024 (`dimensions`); `input_type` is `passage` for stored texts and `query` for a question |
| Documents | `index_docs.py`, `services/chunking.py`, `services/docs_indexing_service.py` | the one-shot job `index-docs` (Compose) cuts `README.md` and `docs/*.md` by headings into pieces of at most 1200 characters and stores their embeddings in `doc_chunks`; a piece whose text did not change is not embedded again |
| Notes | `services/note_embedding_service.py` | a background job (every 10 s, `NOTES_EMBEDDING_INTERVAL_SECONDS`) embeds the notes that have none: a new note, or a note whose text was changed (the update sets `embedding` back to NULL). Saving a note never waits for the model and never fails because of it |
| Search | `repositories/db/doc_chunks_repository.py`, `note_embeddings_repository.py` | `ORDER BY embedding <=> query LIMIT n`, with HNSW indexes |
| Assembly | `services/agent_service.py` | 4 pieces of documents at most, put into the question before the loop; a piece is used only if its distance is small enough (`MAX_DOC_DISTANCE` 0.82). The tool `search_notes` uses `MAX_NOTE_DISTANCE` 0.70, at most 5 notes, each cut to 1500 characters |

**The limits are measured, not guessed.** On real questions a fitting piece had the distance 0.4 to 0.7 and an unrelated one 0.85 and more ("capital of France": 0.91 to 0.95). The numbers of this model lie close together, so the gap is narrow: a very loose question ("cooking" for a note about pasta) can fall outside the limit.

**If the search fails** (the embedding model is down, the database does not answer), the question is still answered, but without the context that failed; `agent.search_errors` counts it. Like the cache that falls back to the database, the search is a help, not a requirement.

**Things the prompt had to learn.** Asked about notes that do not exist, the model once listed 96 invented ones (when it had no tools and no context). Now it must use a tool for notes and say "no matching notes" when a search finds nothing. Asked for an exchange rate, the model gave a number; the prompt limits it to the application and the notes.

**The provider can fail, and there is a fallback.** The free embedding endpoint answered `400 ... DEGRADED function cannot be invoked` for both embedding models of the account for a day (checked with curl), and a hanging call once held a question for 40 seconds. So:

| Failure | What the assistant does |
|---|---|
| the embedding call hangs | it gives up after `EMBEDDING_TIMEOUT_SECONDS` (5 s, a call takes about 0.5 s), not after the 20 s of the chat model |
| the documents cannot be searched | the question is answered without the pieces of the documents (`agent.search_errors`) |
| `search_notes` cannot search by meaning (the embedding model or the vector search failed) | **fallback**: the notes are searched by words in PostgreSQL (`to_tsvector('english', text) @@ to_tsquery(...)`, the words of the query are alternatives, the best match first); the result tells the model "by words: the search by meaning is not available now", so it can tell the user; counted in `agent.search_fallbacks` |
| the words search fails too | an error result: the model says that the tool is not available |
| `get_note`, `list_notes`, `propose_note` | do not need embeddings and keep working |

The search by words is the second line of defence, not a replacement: it does not find a note by meaning ("trip" does not find "journey"), the stemming is English (`travelling` finds `travel`, other languages match the exact word), and it has no index (the table is small; for a big one add a GIN index on `to_tsvector`). The words come from `\w+`, so a query cannot bring an operator of the query language, and it goes to the database as a parameter anyway (checked with `'; DROP TABLE notes; --`).

**Safety of the context.** Notes are written by users, so a note can contain orders for the model. The prompt marks the CONTEXT and the results of the tools as data and not instructions; this lowers the risk, it does not remove it (a model can still be talked into things). That is why **no tool writes**: whatever a note says, the worst result is a wrong text.

## The agent: tools and the loop

An agent is a model plus tools plus a loop: the model answers either with text or with "call this tool"; our code runs the tool (the model never touches the database itself) and gives the result back, until the model answers with text. The loop lives inside **one HTTP request** and ends with the answer.

```
question + pieces of documents
        │
        ▼
 ┌─▶ model ──▶ text? ──yes──▶ answer
 │      │ no: tool calls
 │      ▼
 │   our code runs them (AgentTools), cuts the results
 │      │ results go back as messages with the role "tool"
 └──────┘   at most 4 steps and 20 s, then a message that says which limit was reached
```

| Tool | What it does | Writes? |
|---|---|---|
| `search_notes(query)` | notes close in meaning to the query (up to 5, with ids) | no |
| `get_note(note_id)` | the text of one note | no |
| `list_notes(limit, offset)` | the total and a page of titles with ids (at most 20) | no |
| `propose_note(text)` | remembers a text for the answer: the browser shows it as a card with the button **Save note** | no: the note is created by the ordinary `POST /api/notes` only when the user presses the button |

Rules of the loop (`services/agent_service.py`, `services/agent_tools.py`):

| Rule | Why |
|---|---|
| at most 4 steps (`MAX_AGENT_STEPS`), at most 4 calls in one step | a model can ask for tools for ever; the limit is also the limit of the cost: one question costs one to four calls |
| a new step starts only within 20 s (`AGENT_TIME_BUDGET_SECONDS`); Nginx waits 45 s | with the wait of one model call (20 s) the answer comes before Nginx gives up |
| a result of a tool is at most 4000 characters | one tool cannot fill the conversation |
| an unknown tool, broken JSON, a wrong argument or a failed search is an **error result** for the model, not an exception | the model can react (try again, tell the user); one bad call does not break the answer |
| every call gets a result, also the ones above the limit | the provider requires a result for each call id |
| a metric name is built only from the names of real tools | the model could invent names, and each name would create a metric file |

The documents are not a tool: they are searched once, before the loop (a question about the project needs them every time).

## Layers

| Layer | File | Job |
|---|---|---|
| Handler | `handlers/agent_handler.py` | `POST /api/agent/ask`: validate the question, call the service, return `{"answer": ..., "proposed_note": ... or null}` |
| Schemas | `handlers/schemas.py` | `AskRequest` (strip spaces, 1 to 500 characters), `AnswerOut` |
| Service | `services/agent_service.py` | the loop; takes `AskQuery`, returns `Answer`; counts, measures, logs the number of steps and the tool names (never the text); no HTTP knowledge |
| Tools | `services/agent_tools.py` | the four tools, their descriptions for the model, the checks of the arguments |
| Reader | `repositories/notes_reader_repository_interface.py`, `repositories/db/notes_reader_repository.py` | read-only view of the notes for the tools (its own connection per call, SELECT only) |
| Contract | `clients/llm/llm_client_interface.py` | `chat(messages, tools) -> ChatReply` (a text or tool calls); unlike cache and metrics it **raises**, because without an answer there is nothing to return |
| Types | `domain/chat.py` | `ChatMessage`, `ToolSpec`, `ToolCall`, `ChatReply`: our own types, so no library type goes above the client |
| Prompts | `clients/llm/prompts.py` | the system prompt (the rules and the tools) and the message with the pieces of documents |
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
| `EMBEDDING_TIMEOUT_SECONDS` | `5` | how long to wait for an embedding before the search gives up (the fallback takes over) |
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
| `agent.duration` | timer | time of a whole question in ms (all steps) |
| `agent.steps` | counter | steps of the loop (the model calls) of answered questions |
| `agent.tool.<name>` | counter | calls of a tool by its name (`search_notes`, `get_note`, `list_notes`, `propose_note`; a name the model made up is counted as `unknown`) |
| `agent.tool_errors` | counter | tool calls that ended with an error for the model |
| `agent.search_fallbacks` | counter | `search_notes` used the search by words because the search by meaning was not available |
| `agent.limit_reached` | counter | an answer cut by the limit of steps or time (it is also in `agent.questions`: the question was answered, but not finished) |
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
| `unit/test_agent_service.py` | the loop with a scripted fake model: an answer at once, one tool, several tools, several calls in one step, the step limit, the time limit, an unknown tool, too many calls, a proposed note, metrics, errors, the search in the documents and its failures |
| `unit/test_agent_tools.py` | every tool, bad arguments, a missing note, a failing database, the limit of a page and of a result; the search by meaning is preferred and the fallback to the search by words on each kind of failure (also when both fail); the model is offered four tools and none writes |
| `unit/test_nemotron_client.py` | the library client is replaced by a fake: the request (model, messages, tools, thinking off), tool calls in the reply and in the next request, timeout → `LlmTimeoutError`, other errors → `LlmUnavailableError`, an empty reply is a failure |
| `component/test_agent_handler.py` | statuses `200`, `422`, `503`, `504`, strip of spaces, the limit, log levels, and the real `main.app` without a key |

## Next

Tools that change or delete notes (with a confirmation for every change, and a decision about a stronger protection from the orders hidden in a note), a history of the conversation between requests, a hybrid search (words and meaning), a short list of questions with the expected answers to measure the quality, and showing the sources of an answer in the browser.
