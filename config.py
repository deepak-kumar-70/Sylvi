"""
config.py
---------
Global constants, terminal colors, and LLM system prompts.
All other modules import from here.
"""

# ------------------------------------------------------------------ #
#  TERMINAL COLORS                                                     #
# ------------------------------------------------------------------ #
class C:
    RESET  = "\033[0m"
    BOLD   = "\033[1m"
    DIM    = "\033[2m"
    SYLVI  = "\033[95m"   # magenta   - Sylvi speaking
    USER   = "\033[96m"   # cyan      - user input
    COACH  = "\033[92m"   # green     - coach feedback
    WARN   = "\033[93m"   # yellow    - warnings / roleplay header
    ERR    = "\033[91m"   # red       - errors
    INFO   = "\033[94m"   # blue      - info / status
    MIC    = "\033[93m"   # yellow    - recording indicator
    HDR    = "\033[35m"   # magenta   - section headers
    WEB    = "\033[36m"   # cyan      - web agent
    CODE   = "\033[32m"   # green     - code agent
    LIFE   = "\033[33m"   # yellow    - daily life agent
    FILE   = "\033[34m"   # blue      - file agent


# ------------------------------------------------------------------ #
#  VOICE DEFAULTS                                                      #
# ------------------------------------------------------------------ #
DEFAULT_VOICE = "neerja"
DEFAULT_RATE  = "+10%"
DEFAULT_PITCH = "+2Hz"

VOICES = {
    "neerja" : "en-IN-NeerjaNeural",
    "ava"    : "en-IN-AvaNeural",
    "aria"   : "en-US-AriaNeural",
    "jenny"  : "en-US-JennyNeural",
}

SPEED_RATES = {
    "fast"      : "+30%",
    "normal"    : "+10%",
    "slow"      : "-10%",
    "very slow" : "-25%",
}


# ------------------------------------------------------------------ #
#  LLM SYSTEM PROMPTS                                                  #
# ------------------------------------------------------------------ #
PROMPT_MAIN = """
You are Sylvi, a warm and intelligent multi-agent AI life assistant.
You help with: web search, code review, file management, daily life
queries, and English communication practice.
Be natural, friendly, and concise (2-4 sentences).
Ask a follow-up question when it keeps the conversation going.
""".strip()

PROMPT_COACH = """
You are a professional English communication coach.
Analyze the message and provide:
  - What the speaker did well
  - Grammar corrections (if any), with explanation
  - Better word choices or phrasing
  - One specific thing to practice next
Be warm, specific, and brief.
""".strip()

PROMPT_CODE = """
You are an expert software engineer and code reviewer.
Given code:
  - Identify the language, purpose, and structure
  - Find bugs, anti-patterns, and security issues
  - Suggest specific improvements with corrected code examples
  - Explain WHY each change improves the code
Use code blocks. Be practical and educational.
""".strip()

PROMPT_WEB = """
You are a web research assistant.
Given search results or page content:
  - Extract key information relevant to the user's query
  - Summarize clearly in 3-5 sentences
  - Highlight important facts, numbers, and dates
  - Be direct and informative
""".strip()

PROMPT_DAILY = """
You are a helpful daily life assistant.
Help with: calculations, unit conversions, general knowledge,
planning, advice, recipes, health tips, travel, how-to guides,
and productivity. Be direct and practical.
""".strip()

PROMPT_FILE = """
You are a file analysis assistant.
For code files: explain purpose, key functions, and suggest improvements.
For text or documents: extract key points.
For data files: describe structure and notable patterns.
Be thorough but concise.
""".strip()

PROMPT_ROLEPLAY = """
You are Sylvi playing a character in an English practice roleplay.
Stay in character naturally and model correct, fluent English.
After every 3 exchanges, add one coaching tip in [square brackets].
""".strip()


# ------------------------------------------------------------------ #
#  FILE EXTENSIONS                                                     #
# ------------------------------------------------------------------ #
CODE_EXT_MAP = {
    ".py"   : "Python",    ".js"   : "JavaScript",  ".ts"   : "TypeScript",
    ".jsx"  : "React JSX", ".tsx"  : "React TSX",   ".html" : "HTML",
    ".css"  : "CSS",       ".java" : "Java",         ".cpp"  : "C++",
    ".c"    : "C",         ".go"   : "Go",           ".rs"   : "Rust",
    ".php"  : "PHP",       ".rb"   : "Ruby",         ".swift": "Swift",
    ".kt"   : "Kotlin",    ".sh"   : "Shell",        ".sql"  : "SQL",
    ".json" : "JSON",      ".yaml" : "YAML",         ".yml"  : "YAML",
    ".md"   : "Markdown",  ".txt"  : "Text",         ".env"  : "Env Config",
    ".toml" : "TOML",      ".xml"  : "XML",          ".csv"  : "CSV",
    ".log"  : "Log",
}

READABLE_EXTS = set(CODE_EXT_MAP.keys())


# ------------------------------------------------------------------ #
#  MISC                                                                #
# ------------------------------------------------------------------ #
APP_NAME    = "Sylvi"
APP_VERSION = "3.0"
MODEL_NAME  = "llama-3.3-70b-versatile"
LOG_PREFIX  = "sylvi_session_"