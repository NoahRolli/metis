"""Constants of the Metis integration."""

DOMAIN = "metis"

CONF_URL = "url"
CONF_FALLBACK = "fallback_agent"
# Options: journal on Olymp (Daedalus), empty = no journal
CONF_JOURNAL_URL = "journal_url"
CONF_JOURNAL_TOKEN = "journal_token"

DEFAULT_URL = "http://127.0.0.1:8010"
DEFAULT_FALLBACK = "conversation.ollama_conversation"

# Used when the correction service is down, so lights keep working.
LOCAL_AGENT = "conversation.home_assistant"

# Seconds an open question ("Did you mean ...?") stays valid.
PENDING_TIMEOUT = 30
# Seconds to wait for the correction service.
REQUEST_TIMEOUT = 3
# Seconds to wait for the journal; it runs in the background and never delays an answer.
JOURNAL_TIMEOUT = 5
# Utterances starting with one of these words are never written to the journal.
PRIVATE_WORDS = {"diary", "journal", "private", "secret"}
