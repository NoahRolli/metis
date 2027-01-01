"""Constants of the Metis integration."""

DOMAIN = "metis"

CONF_URL = "url"
CONF_FALLBACK = "fallback_agent"
# Options: journal on Olymp (Daedalus), empty = no journal
CONF_JOURNAL_URL = "journal_url"
CONF_JOURNAL_TOKEN = "journal_token"

# Options: Kokoro on Thoth (tts.py), empty address = Piper speaks
CONF_VOICE_URL = "voice_url"
CONF_VOICE = "voice"
CONF_VOICE_VOLUME = "voice_volume"
VOICES = {"bf_emma": "Emma", "bf_isabella": "Isabella", "bm_fable": "Fable", "bm_george": "George"}
CONF_VOICE_SPEED = "voice_speed"
DEFAULT_SPEED = 1.02  # Kokoro speaks more slowly than Piper; 1 = unchanged
DEFAULT_VOLUME = 2.5  # 1 = unchanged, quieter than Piper; at 3.5 Metis misses her name while speaking
DEFAULT_VOICE = "bf_emma"
PARAGRAPH_PAUSE = 0.8  # seconds of silence between paragraphs
FALLBACK_TTS = "tts.piper"
FALLBACK_TTS_LANGUAGE = "en_GB"
FALLBACK_TTS_VOICE = "en_GB-jenny_dioco-medium"

DEFAULT_URL = "http://127.0.0.1:8010"
DEFAULT_FALLBACK = "conversation.ollama_conversation"

# SearXNG for "search the web for ...", reachable only on this machine (system/searxng)
SEARCH_URL = "http://127.0.0.1:8888"
# One after the other, so that usually only the first one sees the search words
SEARCH_ENGINES = ("google cse", "bing")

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
