"""Constants of the Metis integration."""

DOMAIN = "metis"

CONF_URL = "url"
CONF_FALLBACK = "fallback_agent"

DEFAULT_URL = "http://127.0.0.1:8010"
DEFAULT_FALLBACK = "conversation.ollama_conversation"

# Used when the correction service is down, so lights keep working.
LOCAL_AGENT = "conversation.home_assistant"

# Seconds an open question ("Did you mean ...?") stays valid.
PENDING_TIMEOUT = 30
# Seconds to wait for the correction service.
REQUEST_TIMEOUT = 3
