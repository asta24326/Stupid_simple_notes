# Tests

What is tested, at which level, and what each test checks. Run them with:

```bash
make test    # all tests, no database or Redis needed
make check   # lint + format check + tests (run before every commit)
```

Numbers below are test cases as pytest counts them: a parametrized test counts once per parameter set (334 in total).

## Levels

| Level | What is real | What is replaced | Where it runs | Status |
|---|---|---|---|---|
| Unit | the class or function under test | everything it depends on (fakes) | `make test`, CI | done |
| Component | several of our layers in one process: handlers and middleware, or the service with the cache layers | database and Redis (in-memory fakes) | `make test`, CI | done |
| Integration | our code + a real Postgres or Redis | nothing | not automated | **not written yet** |
| End-to-end | the whole Docker stack through Nginx | nothing | CI, `curl` steps | done for notes, not for cache |

Tests live in folders by level: `backend/tests/unit/` and `backend/tests/component/` (integration tests will get `backend/tests/integration/`). Run one level with `python -m pytest tests/unit` or `python -m pytest tests/component` from `backend/`.

## Test doubles used

| Name | File | What it is |
|---|---|---|
| `FakeNotesRepository` | `tests/fakes.py` | in-memory repository with the same contract as the real one; counts `get_note` and `list_notes` calls (`get_note_call`, `list_notes_call`), so a test can see that the database was not asked. It has no transactions: a rollback does not restore its data |
| `FakeUnitOfWork` | `tests/fakes.py` | records `commits` and `rollbacks`, so tests can see how a block ended; can be told to fail on `commit` |
| `FakeRedisCache` | `tests/fakes.py` | in-memory `CacheInterface` (a dict, no expiration time) that replaces `RedisCache` in the tests of the other cache classes |
| `FakeCountConnection`, `FakePoolForCounting` | `tests/fakes.py` | a connection that answers every query with one fixed number, and a pool for the notes counter that lends it (or fails like a busy database) and writes `open`, `connection`, `close` into one list |
| `FakeLlmClient` | `tests/fakes.py` | a model client that remembers the questions and returns a prepared answer or raises a prepared `LlmError`; no network, no tokens |
| `FakeCompletions` | `tests/unit/test_nemotron_client.py` | stands in for `client.chat.completions` of the `openai` library: remembers the call, answers or raises as told |
| `FakeMetrics` | `tests/fakes.py` | remembers every counter, timer and gauge instead of sending it |
| `BrokenRedisClient`, `EmptyRedisClient` | `tests/unit/test_redis_cache_metrics.py` | a client whose every command fails, and a working one without keys |
| `FakeRedisClient` | `tests/unit/test_redis_cache.py` | stands in for the `redis.Redis` client: keeps strings in a dict, can fail every call with a `RedisError`, counts `delete` calls. It lives in the one file that uses it |
| `FailingCommitUnitOfWork` | `tests/unit/test_cache_invalidation_unit_of_work.py` | a unit of work whose `commit` raises, like a database that refuses to save |
| `FakeConnect`, `FakeConnection` | `tests/unit/test_health_repository.py` | stand in for `psycopg.connect` and its connection |
| `FakeConnectionPool`, `FakeConnection` | `tests/fakes.py` | a pool that gives one fixed connection or raises a given error; both write `rollback` and `putconn` into one shared list, so a test sees the order of the calls. The pool also has `max_size` and `get_stats()` (`pool_size` is a parameter; the default 10 of 10 means "full"), so a test can choose between a busy and an unreachable database |
| `sent_events` (a fixture) | `tests/component/test_error_reporting.py` | starts the SDK through the real `init_sentry` but with a transport that collects the events in a list; turns the SDK off after the test, because the SDK is one global object |

## Summary by area

| Area | Level | File | Cases |
|---|---|---|---|
| Notes service | unit | `unit/test_notes_service.py` | 25 |
| Notes HTTP API | component | `component/test_notes_handler.py` | 32 |
| Unit of work | unit | `unit/test_unit_of_work.py` | 2 |
| Health endpoint | component | `component/test_health_handler.py` | 2 |
| Health database check | unit | `unit/test_health_repository.py` | 3 |
| Request id middleware | component | `component/test_request_id_middleware.py` | 4 |
| Request id rules | unit | `unit/test_request_context.py` | 9 |
| Logging setup | unit | `unit/test_logging_config.py` | 2 |
| Migration runner | unit | `unit/test_migrate.py` | 4 |
| Module imports | unit | `unit/test_imports.py` | 4 |
| Redis cache (`RedisCache`) | unit | `unit/test_redis_cache.py` | 12 |
| Planned cache changes (`InvalidationList`) | unit | `unit/test_invalidation_list.py` | 6 |
| Cache after commit (`CacheInvalidationUnitOfWork`) | unit | `unit/test_cache_invalidation_unit_of_work.py` | 3 |
| Cached repository (`CachedNotesRepository`) | unit | `unit/test_cached_notes_repository.py` | 22 |
| Service with the cache layers | component | `component/test_notes_service_with_cache.py` | 3 |
| Connection pool in `provide_notes_service` | unit | `unit/test_provide_notes_service.py` | 6 |
| Busy database answer (`DatabaseBusyError`) | component | `component/test_database_busy_handler.py` | 2 |
| StatsD client (`StatsdMetrics`) | unit | `unit/test_statsd_metrics.py` | 9 |
| Assistant service (`AgentService`: the loop, the limits, the search in the documents) | unit | `unit/test_agent_service.py` | 20 |
| Tools of the assistant (`AgentTools`) | unit | `unit/test_agent_tools.py` | 26 |
| Embedding client and its stand-in | unit | `unit/test_nemotron_embedding_client.py` | 7 |
| Cutting the documents into pieces | unit | `unit/test_chunking.py` | 5 |
| Indexing of the documents (`DocsIndexingService`) | unit | `unit/test_docs_indexing_service.py` | 5 |
| Embeddings of notes and the background loop | unit | `unit/test_note_embedding_service.py` | 7 |
| Direction of imports between the layers | unit | `unit/test_layers.py` | 6 |
| The set of demo notes and the seed (`scripts/demo_notes*.py`) | unit | `unit/test_demo_notes.py` | 6 |
| The seeder of an empty database (`SeedingService`) | unit | `unit/test_seeding_service.py` | 8 |
| Model client (`NemotronClient`) | unit | `unit/test_nemotron_client.py` | 9 |
| Assistant HTTP API and error mapping | component | `component/test_agent_handler.py` | 14 |
| Errors on purpose for the demo (`/api/demo/fail`) | component | `component/test_demo_handler.py` | 10 |
| The rules and the routes of the demo service (`scripts/demo_runner.py`) | unit | `unit/test_demo_runner.py` | 13 |
| Metrics middleware | component | `component/test_metrics_middleware.py` | 6 |
| Note counters | unit | `unit/test_notes_service_metrics.py` | 9 |
| Cache hit and miss counters | unit | `unit/test_cached_notes_repository_metrics.py` | 4 |
| Cache fallback counter | unit | `unit/test_redis_cache_metrics.py` | 5 |
| Count of notes | unit | `unit/test_notes_count.py` | 2 |
| Notes counter loop (`notes_total`) | unit | `unit/test_notes_total.py` | 4 |
| Lifespan and the notes counter | component | `component/test_lifespan.py` | 1 |
| Error tracking setup (`init_sentry`, `remove_private_data`) | unit | `unit/test_sentry_setup.py` | 8 |
| What reaches the tracker | component | `component/test_error_reporting.py` | 9 |

## Notes service (`unit/test_notes_service.py`, unit, 25)

The service is built on `FakeNotesRepository` and `FakeUnitOfWork`.

| Test | What it checks |
|---|---|
| `test_create_note_returns_note_with_text` | a valid text gives a stored note with that text and the first id |
| `test_create_note_rejects_empty_text` | empty text raises `EmptyTextError` |
| `test_create_note_accepts_whitespace_only_text` | text of only spaces is allowed (documented rule) |
| `test_create_note_accepts_text_of_max_length` | exactly the maximum length is still accepted (boundary) |
| `test_create_note_rejects_text_longer_than_max_length` | one character over the limit raises `TextTooLongError` |
| `test_list_notes_returns_newest_first` | the list starts with the most recently created note |
| `test_get_note_returns_the_note` | an existing note is returned by id |
| `test_get_note_raises_when_note_is_missing` | an unknown id raises `NoteNotFoundError` |
| `test_update_note_changes_text` | update replaces the text and keeps the id |
| `test_update_note_raises_when_note_is_missing` | updating an unknown id raises `NoteNotFoundError` |
| `test_update_note_rejects_empty_text` | the same text rules apply to update as to create |
| `test_delete_note_removes_it_from_the_list` | after delete the note is no longer listed |
| `test_delete_note_raises_when_note_is_missing` | deleting an unknown id raises `NoteNotFoundError` |
| `test_create_note_commits_once` | a successful write is exactly one commit, no rollback |
| `test_invalid_text_does_not_open_a_transaction` | invalid text is refused before the block: no commit, no rollback |
| `test_update_of_a_missing_note_rolls_back` | not found inside the block ends with one rollback, no commit |
| `test_delete_of_a_missing_note_rolls_back` | the same for delete |
| `test_list_notes_returns_the_requested_page` | `limit` and `offset` cut one page out of the newest-first list |
| `test_list_notes_offset_beyond_the_end_gives_an_empty_page` | a page past the last note is an empty list, not an error |
| `test_list_notes_without_arguments_uses_the_default_page` | calling without arguments still returns notes |
| `test_create_note_logs_event_without_note_text` | one INFO line with the id; the note text never reaches the log |
| `test_delete_notes_removes_all_requested_notes` | batch delete removes exactly the requested notes in one commit |
| `test_delete_notes_with_a_missing_id_rolls_back_and_names_it` | one unknown id fails the whole batch: one rollback, no commit, message names the id |
| `test_delete_notes_ignores_repeated_ids` | the same id twice is deleted once, no error |
| `test_delete_notes_logs_event_without_note_text` | one INFO line with sorted ids; no note text in the log |

## Notes HTTP API (`component/test_notes_handler.py`, component, 32)

A `FastAPI` app is built like `main.py` does, but on a fake repository, and called through `TestClient`.

| Test | Cases | What it checks |
|---|---|---|
| `test_client_errors_are_logged_as_warning` | 9 | for each bad request (empty text, too long, wrong type, unknown id on get/put/delete/batch, `limit=0`, empty batch) the status is right, exactly one WARNING is logged, and no ERROR |
| `test_batch_delete_rejects_invalid_body` | 7 | empty list, zero id, negative id, string instead of list, one bad item among good ones, over the batch limit, missing field: all give 422 with the single error format |
| `test_create_returns_201_and_the_note` | 1 | creating returns 201 and the note |
| `test_create_with_empty_text_returns_400` | 1 | empty text is 400 with a readable reason |
| `test_create_with_10001_characters_returns_400` | 1 | one character over the limit is 400 |
| `test_create_with_wrong_type_returns_422` | 1 | a number instead of a string is stopped by FastAPI with 422 |
| `test_get_returns_the_note` | 1 | an existing note is read by id |
| `test_get_missing_note_returns_404` | 1 | unknown id is 404 with the domain message |
| `test_update_changes_the_text` | 1 | PUT replaces the text and keeps the id |
| `test_delete_returns_204_and_the_note_is_gone` | 1 | DELETE answers 204 without body, then GET gives 404 |
| `test_batch_delete_returns_204_and_the_notes_are_gone` | 1 | batch delete removes only the requested notes |
| `test_batch_delete_with_a_missing_id_returns_404` | 1 | one unknown id is 404 and the message names it |
| `test_list_returns_the_requested_page` | 1 | `limit` and `offset` in the address cut a page |
| `test_list_without_parameters_returns_the_notes` | 1 | the call without parameters still works |
| `test_list_with_limit_zero_returns_422` | 1 | `limit=0` is rejected |
| `test_list_with_limit_above_the_maximum_returns_422` | 1 | `limit=101` is rejected |
| `test_list_with_negative_offset_return_422` | 1 | `offset=-1` is rejected |
| `test_validation_error_does_not_log_user_input` | 1 | a rejected value reaches neither the response nor the log |

## Unit of work (`unit/test_unit_of_work.py`, unit, 2)

| Test | What it checks |
|---|---|
| `test_commits_when_the_block_finishes` | a block without exception ends with one commit |
| `test_rolls_back_when_block_raises` | an exception inside the block ends with one rollback and no commit |

## Health (`component/test_health_handler.py` component 2, `unit/test_health_repository.py` unit 3)

| Test | What it checks |
|---|---|
| `test_health_is_ok_when_database_is_up` | endpoint answers 200 with `{"status": "ok"}` |
| `test_health_is_503_when_database_is_down` | endpoint answers 503 in the usual error format, no details for the client |
| `test_returns_true_when_database_answers` | connection and query work: `True`, nothing logged |
| `test_returns_false_and_warns_when_connect_fails` | cannot connect: `False` and one WARNING with the reason |
| `test_returns_false_and_warns_when_query_fails` | connected but the query fails: `False` and one WARNING with the reason |

## Request id (`component/test_request_id_middleware.py` component 4, `unit/test_request_context.py` unit 9)

| Test | Cases | What it checks |
|---|---|---|
| `test_response_has_generated_request_id` | 1 | no header sent: the response carries a generated 8-character id |
| `test_response_keeps_request_id_from_header` | 1 | a safe id from the client is kept |
| `test_unsafe_request_id_is_replaced` | 1 | an unsafe id is replaced |
| `test_unexpected_error_returns_500_and_logs_once` | 1 | a bug gives 500 with the id header, no internal detail in the response, exactly one ERROR with traceback in the log |
| `test_safe_header_value_is_kept` | 3 | letters, digits, dash, underscore, and a 64-character id pass unchanged |
| `test_unsafe_header_value_is_replaced` | 6 | `None`, empty, newline (log injection), space, 65 characters, non-ASCII are replaced by a safe 8-character id |

## Logging setup (`unit/test_logging_config.py`, unit, 2)

| Test | What it checks |
|---|---|
| `test_filter_uses_dash_when_no_request_id_set` | outside a request the filter writes `-` |
| `test_filter_uses_request_id_from_context` | inside a request the filter copies the stored id into the record |

## Migration runner (`unit/test_migrate.py`, unit, 4)

| Test | What it checks |
|---|---|
| `test_pending_files_skip_applied_versions` | already applied versions are not run again |
| `test_pending_files_is_empty_when_everything_is_applied` | second run has nothing to do (idempotency) |
| `test_pending_files_keep_the_original_order` | a gap in the middle does not change the order of the rest |
| `test_find_migration_files_returns_only_sql_files_sorted` | only `.sql` files are found, sorted by number |

## Module imports (`unit/test_imports.py`, unit, 4)

| Test | Cases | What it checks |
|---|---|---|
| `test_module_can_be_imported` | 4 | modules no other test imports (real DB repository, real unit of work, notes handler, error handlers) load without errors |

## Redis cache (`unit/test_redis_cache.py`, unit, 12)

The real `RedisCache` is built on a `FakeRedisClient`. The fake only controls what the client answers (data, or an error), so the tests check what `RedisCache` does with it.

| Test | What it checks |
|---|---|
| `test_set_returns_none_after_data_set` | `set` writes the value into the client |
| `test_set_logs_warning` | a Redis failure on `set` does not escape and gives one `WARNING` with the reason |
| `test_get_returns_the_value_stored_in_redis` | the stored string is returned unchanged |
| `test_get_returns_none_when_the_key_is_missing` | a missing key is `None` |
| `test_get_returns_none_and_warns_when_redis_fails` | a Redis failure on `get` gives `None` and one `WARNING` |
| `test_delete_removes_the_given_keys_and_keeps_the_others` | only the named keys disappear |
| `test_delete_ignores_a_missing_key` | a key that does not exist is not an error |
| `test_delete_without_keys_does_not_call_redis` | no keys means no request (Redis rejects `DEL` without keys); checked with the call counter |
| `test_delete_does_not_raise_and_warns_when_redis_fails` | a Redis failure on `delete` gives one `WARNING` and no exception |
| `test_increment_of_a_missing_key_starts_from_one` | a counter that does not exist is created and the first value is 1 |
| `test_increment_returns_the_next_number` | an existing counter grows by one and the new value is returned |
| `test_increment_returns_none_and_warns_when_redis_fails` | a Redis failure gives `None` and one `WARNING` |

Not checked: that `set` passes the lifetime as `ex=` (fakes cannot show that Redis really expires the key).

## Planned cache changes (`unit/test_invalidation_list.py`, unit, 6)

| Test | What it checks |
|---|---|
| `test_nothing_changes_in_the_cache_before_apply` | planning only writes things down; the cache is untouched until `apply` |
| `test_apply_deletes_the_planned_keys_and_keeps_the_others` | only the planned keys disappear |
| `test_apply_increments_the_planned_counter` | an existing counter grows by one |
| `test_a_counter_planned_twice_is_incremented_once` | one operation moves a counter by one, however often it was planned |
| `test_apply_forgets_the_plan` | a second `apply` does nothing |
| `test_clear_forgets_the_plan` | after `clear` (rollback) `apply` has nothing to do |

## Cache after commit (`unit/test_cache_invalidation_unit_of_work.py`, unit, 3)

| Test | What it checks |
|---|---|
| `test_commit_applies_the_planned_changes` | one commit of the real unit of work, then the planned keys are deleted and the counter grows |
| `test_rollback_forgets_the_planned_changes` | one rollback, no commit, the cache stays as it was and the plan is gone |
| `test_failed_commit_leaves_the_cache_as_it_was` | the database refused to save, so the cache is not cleaned (the order "commit first, cache second") |

## Cached repository (`unit/test_cached_notes_repository.py`, unit, 22)

Built on `FakeNotesRepository` and `FakeRedisCache`. The call counters show whether the database was asked. A write only plans changes, so these tests call `invalidation_list.apply(cache)` to play the commit that the unit of work does in the real app.

| Method | Test | What it checks |
|---|---|---|
| `get_note` | `test_get_note_second_read_comes_from_the_cache` | the second read of a note does not ask the database |
| | `test_get_note_does_not_cache_a_missing_note` | `None` is not remembered: every read asks the database |
| | `test_get_note_reads_the_database_when_the_cached_entry_is_damaged` | garbage in the cache is a miss: the real note is returned |
| | `test_get_note_replaces_a_damaged_entry_with_a_good_one` | after one read the entry is repaired |
| | `test_get_note_logs_a_warning_when_the_cached_entry_is_damaged` | one `WARNING` says the cache holds garbage |
| `list_notes` | `test_list_notes_second_read_comes_from_the_cache` | the second read of a page does not ask the database |
| | `test_list_notes_caches_an_empty_list` | an empty page is a normal answer and is remembered |
| | `test_list_notes_caches_pages_with_different_limit_and_offset_separately` | two pages of the same data are not mixed up |
| | `test_list_notes_reads_the_database_when_the_cached_page_is_damaged` | garbage in the cache is a miss |
| | `test_list_notes_replaces_a_damaged_page_with_a_good_one` | after one read the page is repaired |
| `create_note` | `test_create_note_does_not_touch_the_cache_before_the_commit` | until the plan is applied, the old page is still served |
| | `test_create_note_makes_the_next_list_read_see_the_new_note_after_the_commit` | after the plan is applied, the page is read again and contains the new note |
| `update_note` | `test_update_note_makes_the_next_get_note_return_the_new_text_after_the_commit` | the old entry of the note is gone after the commit |
| | `test_update_note_makes_the_next_list_read_see_the_new_text_after_the_commit` | the old page is not used any more |
| | `test_update_note_of_a_missing_note_plans_nothing` | nothing changed in the database, so nothing is cleaned |
| `delete_note` | `test_delete_note_makes_the_next_get_note_go_to_the_database_after_the_commit` | the entry of the deleted note is gone |
| | `test_delete_note_makes_the_next_list_read_without_the_note_after_the_commit` | the old page is not used any more |
| | `test_delete_note_of_a_missing_note_plans_nothing` | `False` is returned and the cache is untouched |
| `delete_notes` | `test_delete_notes_removes_only_the_entries_of_the_really_deleted_notes_after_the_commit` | an entry of a kept note survives |
| | `test_delete_notes_makes_the_next_list_read_without_the_deleted_notes_after_the_commit` | one counter bump retires every cached page |
| | `test_delete_notes_of_missing_notes_plans_nothing` | an empty result plans nothing |
| | `test_delete_notes_returns_the_ids_of_the_really_deleted_notes` | the caller gets the real result (this test was added after a missing `return` was found) |

## Service with the cache layers (`component/test_notes_service_with_cache.py`, component, 3)

The chain is assembled as in `main.py` (`NotesService` + `CachedNotesRepository` + `CacheInvalidationUnitOfWork`, one shared `InvalidationList`), with fakes instead of Postgres and Redis. Only service methods are called; nobody calls `apply` by hand. These tests catch wiring mistakes that the unit tests cannot see (for example, a repository and a unit of work holding different lists).

| Test | What it checks |
|---|---|
| `test_update_note_makes_the_next_get_note_return_the_new_text` | a user changes a note and reads it at once: the new text, not the cached old one |
| `test_create_note_makes_the_next_list_notes_include_the_new_note` | a user creates a note and opens the list: the new note is there |
| `test_delete_notes_with_a_missing_id_leaves_the_cache_as_it_was` | the batch is rolled back, so the cached entry and the cached page are still served from the cache |

## Connection pool (`unit/test_provide_notes_service.py`, unit, 6)

`main.pool` is replaced by a `FakeConnectionPool` (`monkeypatch.setattr`), and the generator `provide_notes_service` is driven by hand: `next()` gives the service, the second `next()` ends the request, `throw()` makes the handler fail. `tests/conftest.py` sets the three required `POSTGRES_*` variables (only when they are missing), `LOG_LEVEL=WARNING` and an empty `SENTRY_DSN` (always, even if `.env` holds one: a test must never send a report to a real tracker), because importing `main.py` reads the settings, configures logging and starts the SDK.

| Test | What it checks |
|---|---|
| `test_provide_notes_service_gives_the_connection_back_after_the_request` | a normal request returns the connection to the pool once |
| `test_provide_notes_service_rolls_back_before_giving_the_connection_back` | the order is `rollback`, then `putconn` |
| `test_provide_notes_service_gives_the_connection_back_when_the_request_fails` | the handler fails: the error goes on and the connection is still returned |
| `test_provide_notes_service_raises_database_busy_error_when_the_pool_times_out` | `PoolTimeout` becomes `DatabaseBusyError` and the original error is its cause |
| `test_provide_notes_service_does_not_return_a_connection_it_never_got` | on a timeout `putconn` is not called |
| `test_provide_notes_service_raises_database_unreachable_error_when_the_pool_cannot_open_connections` | the pool timed out and holds fewer connections than its maximum: `DatabaseUnreachableError`, the cause is kept, `putconn` is not called |

## Busy database (`component/test_database_busy_handler.py`, component, 2)

| Test | What it checks |
|---|---|
| `test_database_busy_error_gives_503_in_the_usual_error_format` | `503` and `{"detail": "Service is busy, try again later"}` |
| `test_database_busy_error_is_logged_as_one_warning` | one `WARNING`, no `ERROR` with a traceback |

## Error tracking setup (`unit/test_sentry_setup.py`, unit, 8)

`monkeypatch` replaces `sentry_sdk.init` with a function that writes its arguments into a list, so nothing starts and nothing touches the network.

| Test | What it checks |
|---|---|
| `test_init_sentry_does_nothing_without_a_dsn` | an empty DSN: `False` and `init` is not called |
| `test_init_sentry_starts_the_sdk_with_the_privacy_options` | with a DSN: environment, release, the `data_collection` options (no user info, no cookies, a white list of headers, no bodies, no variables), `include_local_variables=False`, `max_request_body_size="never"` and the filter are passed |
| `test_init_sentry_passes_no_release_when_it_is_empty` | an empty release becomes `None` |
| `test_init_sentry_turns_off_events_made_from_log_lines` | the logging integration makes no events: a card appears only by an explicit call |
| `test_remove_private_data_removes_the_body_and_the_cookies` | `data` and `cookies` are removed, the rest of the request stays |
| `test_remove_private_data_keeps_only_the_safe_headers` | a white list: `Authorization` and `Cookie` go, `User-Agent` and `X-Request-Id` stay |
| `test_remove_private_data_lets_an_event_without_a_request_through` | an error outside a request is not touched |
| `test_remove_private_data_leaves_no_note_text_in_the_event` | the text is in no place of the event after the filter |

## What reaches the tracker (`component/test_error_reporting.py`, component, 9)

A small app with the real error handlers and the request id middleware, a failing dependency, and the real SDK with a transport class that collects events (`CollectingTransport`, used by the fixture `sent_events`). The fixture turns the SDK off after each test: it is one global object, and a test must not depend on the order of the others. The note text in the leak test is built from two parts, because a traceback shows source lines and the whole text written once could appear in an event by chance.

| Test | What it checks |
|---|---|
| `test_an_unexpected_error_is_reported_once_as_an_error` | `500`, exactly one event, level `error` |
| `test_a_busy_database_is_reported_once_as_a_warning` | `503`, one event, level `warning`, `DatabaseBusyError` |
| `test_an_unreachable_database_is_reported_once_as_an_error` | `503`, one event, level `error`, `DatabaseUnreachableError` |
| `test_busy_and_unreachable_make_two_different_problems` | two exception types, so two cards |
| `test_client_mistakes_are_not_reported` (3 cases) | `404`, `400` and `422` make no event |
| `test_the_event_carries_the_request_id_as_a_tag` | the header `X-Request-Id` becomes the tag `request_id` |
| `test_the_note_text_never_reaches_the_event` | a failing request with a text and a token: neither is in the event |

Checked by breaking the code: with the privacy settings removed the last test fails.

## StatsD client (`unit/test_statsd_metrics.py`, unit, 9)

A real UDP socket on a free local port plays StatsD; `monkeypatch` replaces DNS. Port `0` as a destination gives a real sending error.

| Test | What it checks |
|---|---|
| `test_increment_sends_a_counter_line` | the line `name:1\|c` arrives |
| `test_timing_sends_a_timer_line` | the line `name:value\|ms` arrives |
| `test_gauge_sends_a_gauge_line` | the line `name:value\|g` arrives |
| `test_increment_does_not_raise_when_sending_fails` | a sending error stays inside and is logged |
| `test_increment_logs_one_warning_per_interval` | two failures within the interval give one warning |
| `test_increment_logs_again_after_the_interval` | after the interval a warning is written again |
| `test_increment_drops_the_metric_while_the_name_does_not_resolve` | no address: nothing is sent, so DNS never runs in a request |
| `test_resolve_ip_address_picks_up_a_new_address` | a changed IP replaces the old one |
| `test_resolve_ip_address_keeps_the_old_address_when_dns_fails` | a DNS failure does not lose the known address |

## Metrics middleware (`component/test_metrics_middleware.py`, component, 6)

Both middlewares are registered as in `main.py`.

| Test | What it checks |
|---|---|
| `test_metrics_middleware_names_the_metric_after_the_route_template` | different ids give one metric name |
| `test_metrics_middleware_records_the_duration` | a timer is sent for the route |
| `test_metrics_middleware_counts_a_client_error_as_4xx` | status class 4xx |
| `test_metrics_middleware_counts_an_unexpected_error_as_5xx` | a bug in a handler is counted as 5xx |
| `test_metrics_middleware_uses_one_name_for_unknown_paths` | unknown paths share the name `unknown` |
| `test_metrics_middleware_does_not_put_an_unknown_method_into_the_name` | an invented method becomes `OTHER` |

## Business and cache counters (unit, 18)

| File | What it checks |
|---|---|
| `unit/test_notes_service_metrics.py` (9) | one counter after a successful create, update, delete; one per deleted note in a batch (repeated ids once); nothing for invalid text, a missing note or a failed commit |
| `unit/test_cached_notes_repository_metrics.py` (4) | miss then hit for a note and a page; a damaged entry is a miss |
| `unit/test_redis_cache_metrics.py` (5) | a fallback for each failing command; a missing key is not a fallback |

## Notes counter (unit 6, component 1)

| Test | What it checks |
|---|---|
| `test_count_notes_returns_the_number_from_the_database` | the number from the first column of the first row |
| `test_count_notes_leaves_deleted_notes_out` | the query filters `deleted_at IS NULL` |
| `test_report_notes_total_sends_the_number_of_notes_as_a_gauge` | one gauge `notes.total` with the counted number |
| `test_report_notes_total_logs_a_warning_and_sends_nothing_when_the_database_fails` | a database failure is one `WARNING` and no gauge |
| `test_report_notes_total_forever_reports_at_once_and_stops_when_the_flag_is_set` | with the flag raised the loop reports once and ends without waiting |
| `test_report_notes_total_forever_reports_again_after_the_interval` | after the interval it reports again (the loop ends itself through a metrics fake that raises the flag) |
| `test_lifespan_stops_the_notes_counter_before_closing_the_pool` | the order is `open`, one count, `close`: the thread is finished before the pool is closed |

## End-to-end checks in CI

The CI starts the stack with `docker compose up --build --wait` and calls it from outside with `curl` (steps in `.github/workflows/ci.yml`):

| Check | What it proves |
|---|---|
| database answers `SELECT 1` | Postgres is up |
| `GET /` contains "Stupid simple notes taker" | Nginx serves the static page |
| `GET /api/health` is 200 with a `status` field | Nginx → app → database works |
| `GET /api/notes` is 200 | the list endpoint works on the real database |
| `POST /api/notes` is 201, then the note is in the list | write and read on the real database |
| empty text, too long text, and text of the maximum length | validation boundaries through the whole stack |

## Not covered yet

| Gap | Why it matters |
|---|---|
| Integration with a real Postgres (SQL of `DbNotesRepository`, migrations) | unit tests use fakes, so wrong SQL would pass |
| Integration with a real Redis (TTL, `INCRBY`, timeouts, `decode_responses`) | fakes cannot show real Redis behavior |
| Rollback with real data | `FakeNotesRepository` has no transactions, so the cache tests check the cache, not the restored data |
| Metrics in the running stack (Graphite receives, the dashboard shows data) | checked by hand only |
| `scripts/simulate_users.py` and the `chaos-*` commands | checked by hand only |
| That `RedisCache.set` passes the lifetime as `ex=` | invisible for a fake; an integration test with a real Redis would show it |
| The whole chain with a broken Redis (`RedisCache` + failing client under the service) | each piece is tested alone (`RedisCache` never raises, the repository treats `None` as a miss), but not together |
| The tracker itself (GlitchTip receives, groups, shows) and the busy / unreachable decision on a real pool | checked by hand (`make chaos-db`, a dump of the tracker database for the note text); the tests use a transport that collects events |
| Real pool (open at startup, size limit, `503` when exhausted, nothing leaks) | the fake pool cannot show it; it was checked by hand with ApacheBench and `pg_stat_activity` (see README, "Database connection pool") |
| End-to-end cache checks in CI (second read from cache, Redis stopped) | the cache is verified by hand and with unit and component tests only |

## Cache scenarios and where they are tested

| Scenario | Expected | Tested in |
|---|---|---|
| first and second read of a note | second answer from the cache, database not called | `CachedNotesRepository.get_note` |
| read of a missing note | `None`, nothing cached | `CachedNotesRepository.get_note` |
| first and second read of a list | second answer from the cache | `CachedNotesRepository.list_notes` |
| list with other `limit` / `offset` | separate cache entry, no mix-up | `CachedNotesRepository.list_notes` |
| empty list | cached too | `CachedNotesRepository.list_notes` |
| create, then read the list | the new note is in the list | `CachedNotesRepository.create_note`, service component test |
| read, update, read again | new text | `CachedNotesRepository.update_note`, service component test |
| read list, update, read list | new text in the list | `CachedNotesRepository.update_note` |
| read, delete, read again | the note is gone | `CachedNotesRepository.delete_note` |
| read list, delete, read list | the note is gone from the list | `CachedNotesRepository.delete_note` |
| batch delete, read list | all deleted notes are gone | `CachedNotesRepository.delete_notes` |
| update or delete of a missing note | cache unchanged | `CachedNotesRepository`, plans-nothing tests |
| batch delete with a missing id (rollback) | cache unchanged | `CacheInvalidationUnitOfWork`, service component test |
| the database refuses to commit | cache unchanged | `CacheInvalidationUnitOfWork` |
| Redis down on read or write | no exception, `WARNING`, the caller goes to the database | `RedisCache` (every method) |
| damaged cache entry | treated as a miss, entry rewritten | `CachedNotesRepository.get_note`, `list_notes` |
