import sentry_sdk
from sentry_sdk.integrations.logging import LoggingIntegration
from sentry_sdk.types import Event, Hint

# Headers that are safe to keep in an error report; every other header is removed
SAFE_HEADERS = {"user-agent", "content-type", "content-length", "x-request-id"}


# Starts the Sentry SDK once, at application startup.
#
# The SDK lives inside our process: it catches an unexpected error, packs it
# (traceback, environment, release) and sends it to the tracker in a background
# thread, so a request never waits for the tracker.
#
# An empty DSN (the address of the tracker) turns everything off: the app must
# not depend on the tracker.
#
# Privacy: a note's text must never leave the app, so the SDK is told not to send
#   data_collection                 - what the SDK collects by itself; every category is named here,
#                                     because an omitted one falls back to a default that collects
#       user_info False             - no IP address or user data
#       cookies off                 - no cookies
#       http_headers allowlist      - only the headers of SAFE_HEADERS
#       http_bodies []              - no request body (it holds the note text)
#       url_query_params allowlist  - only limit and offset
#       database_query_data False   - no values of SQL queries
#       stack_frame_variables False - no values of local variables in the traceback
#   include_local_variables=False and max_request_body_size="never" repeat the last two
#   the older way: a second line of defence, and remove_private_data is the third
def init_sentry(dsn: str, environment: str, release: str) -> bool:
    """Start the Sentry SDK. An empty DSN means "do nothing": the app does not need the tracker.
    Returns True when the SDK was started."""
    if dsn == "":
        return False

    sentry_sdk.init(
        dsn=dsn,
        environment=environment,
        release=release or None,  # an empty string from the settings means "no release"
        data_collection={
            "user_info": False,
            "cookies": {"mode": "off"},
            "http_headers": {"request": {"mode": "allowlist", "terms": sorted(SAFE_HEADERS)}},
            "http_bodies": [],
            "url_query_params": {"mode": "allowlist", "terms": ["limit", "offset"]},
            "database_query_data": False,
            "stack_frame_variables": False,
        },
        include_local_variables=False,
        max_request_body_size="never",
        before_send=remove_private_data,
        integrations=[LoggingIntegration(event_level=None)],  # disabling automatic logs catching and creating cards
    )
    return True


def remove_private_data(event: Event, hint: Hint) -> Event | None:
    """Runs before every event is sent: remove what must never leave the app, then let it go."""
    request = event.get("request")
    if request is not None:
        request.pop("data", None)
        request.pop("cookies", None)
        headers = request.get("headers", {})
        request["headers"] = {name: value for name, value in headers.items() if name.lower() in SAFE_HEADERS}
    return event
