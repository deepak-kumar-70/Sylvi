"""
brain.py
--------
SylviBrain - multi-agent LLM core built on Groq + LangChain.

Each method calls the best-tuned LLM instance for its task:
  llm        - conversational chat  (temperature 0.75)
  llm_code   - code analysis        (temperature 0.15)
  llm_web    - web summarisation    (temperature 0.25)
  llm_life   - daily life answers   (temperature 0.45)
  llm_coach  - communication coach  (temperature 0.20)
"""

import re
import json
from typing import Dict, List, Optional

from langchain_groq import ChatGroq
from langchain.schema import HumanMessage, SystemMessage, AIMessage

from config import (
    C, MODEL_NAME,
    PROMPT_MAIN, PROMPT_COACH, PROMPT_CODE,
    PROMPT_WEB, PROMPT_DAILY, PROMPT_FILE, PROMPT_ROLEPLAY,
)


class SylviBrain:
    """Core multi-agent reasoning engine."""

    def __init__(self, api_key: str) -> None:
        _base = dict(groq_api_key=api_key, model_name=MODEL_NAME)

        self.llm       = ChatGroq(**_base, temperature=0.75, max_tokens=350)
        self.llm_code  = ChatGroq(**_base, temperature=0.15, max_tokens=900)
        self.llm_web   = ChatGroq(**_base, temperature=0.25, max_tokens=500)
        self.llm_life  = ChatGroq(**_base, temperature=0.45, max_tokens=450)
        self.llm_coach = ChatGroq(**_base, temperature=0.20, max_tokens=500)

        self.history: List = []          # main conversation history
        print(f"{C.INFO}  AI Brain   : Groq  {MODEL_NAME}{C.RESET}")

    # -------------------------------------------------------------- #
    #  HELPERS                                                         #
    # -------------------------------------------------------------- #
    @staticmethod
    def _run(llm: ChatGroq, messages: list) -> str:
        return llm.invoke(messages).content

    # -------------------------------------------------------------- #
    #  MAIN CHAT                                                       #
    # -------------------------------------------------------------- #
    def chat(self, user_text: str) -> str:
        msgs = [SystemMessage(content=PROMPT_MAIN)]
        msgs += self.history[-14:]           # last 7 turns
        msgs.append(HumanMessage(content=user_text))
        reply = self._run(self.llm, msgs)
        self.history += [HumanMessage(content=user_text), AIMessage(content=reply)]
        return reply

    # -------------------------------------------------------------- #
    #  CODE ANALYSIS                                                   #
    # -------------------------------------------------------------- #
    def analyze_code(self, code: str, filename: str = "",
                     question: str = "") -> str:
        prompt = f"File: {filename}\n\n```\n{code[:7000]}\n```"
        if question:
            prompt += f"\n\nUser question: {question}"
        return self._run(self.llm_code, [
            SystemMessage(content=PROMPT_CODE),
            HumanMessage(content=prompt),
        ])

    # -------------------------------------------------------------- #
    #  WEB SUMMARISATION                                               #
    # -------------------------------------------------------------- #
    def summarize_web(self, url: str, content: str,
                      query: str = "") -> str:
        prompt = f"URL: {url}\nQuery: {query}\n\nContent:\n{content[:5000]}"
        return self._run(self.llm_web, [
            SystemMessage(content=PROMPT_WEB),
            HumanMessage(content=prompt),
        ])

    def summarize_search_results(self, query: str,
                                  results: List[Dict]) -> str:
        context = "\n\n".join(
            f"[{r['title']}]\n{r['snippet']}\n{r['url']}"
            for r in results[:5] if r.get("title")
        )
        prompt = f"User searched for: {query}\n\nSearch results:\n{context}"
        return self._run(self.llm_web, [
            SystemMessage(content=PROMPT_WEB),
            HumanMessage(content=prompt),
        ])

    # -------------------------------------------------------------- #
    #  DAILY LIFE                                                      #
    # -------------------------------------------------------------- #
    def answer_daily(self, query: str, context: str = "") -> str:
        prompt = f"Context:\n{context}\n\nQuery: {query}" if context else query
        return self._run(self.llm_life, [
            SystemMessage(content=PROMPT_DAILY),
            HumanMessage(content=prompt),
        ])

    # -------------------------------------------------------------- #
    #  FILE ANALYSIS                                                   #
    # -------------------------------------------------------------- #
    def analyze_file(self, fdata: Dict, question: str = "") -> str:
        prompt = (
            f"File: {fdata['name']}  "
            f"({fdata.get('lines', 0)} lines, {fdata.get('language', 'unknown')})\n\n"
            f"{fdata.get('content', '')[:8000]}"
        )
        if question:
            prompt += f"\n\nQuestion: {question}"
        if fdata.get("truncated"):
            prompt += "\n[File was truncated]"
        return self._run(self.llm_code, [
            SystemMessage(content=PROMPT_FILE),
            HumanMessage(content=prompt),
        ])

    # -------------------------------------------------------------- #
    #  FILE CONTENT GENERATION                                         #
    # -------------------------------------------------------------- #
    def generate_file_content(self, description: str) -> str:
        """Generate file content from a description. Returns content only."""
        return self._run(self.llm_code, [
            SystemMessage(
                content=(
                    "Generate high-quality file content. "
                    "Return ONLY the file content with no explanation, "
                    "no markdown fences, and no preamble."
                )
            ),
            HumanMessage(content=description),
        ])

    # -------------------------------------------------------------- #
    #  COACHING                                                        #
    # -------------------------------------------------------------- #
    def coach_feedback(self, text: str) -> str:
        return self._run(self.llm_coach, [
            SystemMessage(content=PROMPT_COACH),
            HumanMessage(content=f'Analyze this message:\n\n"{text}"'),
        ])

    def vocabulary(self, word: str) -> str:
        prompt = (
            f"Teach the word '{word}':\n"
            "- Definition\n- Pronunciation guide\n"
            "- 3 example sentences\n- Synonyms and antonyms\n- Memory trick"
        )
        return self._run(self.llm_coach, [
            SystemMessage(content="You are an expert vocabulary coach."),
            HumanMessage(content=prompt),
        ])

    def generate_topic(self) -> str:
        return self._run(self.llm, [
            SystemMessage(content="Generate conversation practice scenarios."),
            HumanMessage(
                content=(
                    "Give one engaging English practice topic with "
                    "5 vocabulary words and a starter line."
                )
            ),
        ])

    def daily_challenge(self) -> str:
        return self._run(self.llm, [
            SystemMessage(content="You are a communication coach."),
            HumanMessage(
                content=(
                    "Create a specific daily communication challenge: "
                    "what to do, why it helps, and how to do it today."
                )
            ),
        ])

    # -------------------------------------------------------------- #
    #  SESSION SUMMARY                                                 #
    # -------------------------------------------------------------- #
    def session_summary(self, stats: Dict) -> str:
        return self._run(self.llm_coach, [
            SystemMessage(
                content=(
                    "Write a warm, personalized coaching session summary. "
                    "Be encouraging. Give 2-3 specific tips for next session."
                )
            ),
            HumanMessage(content=f"Session stats: {json.dumps(stats)}"),
        ])

    # -------------------------------------------------------------- #
    #  ROLEPLAY                                                        #
    # -------------------------------------------------------------- #
    def roleplay_start(self, scenario: str) -> str:
        return self._run(self.llm, [
            SystemMessage(content=PROMPT_ROLEPLAY + f"\n\nScenario: {scenario}"),
            HumanMessage(content="Begin with a natural opening line."),
        ])

    def roleplay_continue(self, scenario: str, user_text: str,
                          history: List) -> str:
        msgs = [SystemMessage(content=PROMPT_ROLEPLAY + f"\n\nScenario: {scenario}")]
        msgs += history[-10:]
        msgs.append(HumanMessage(content=user_text))
        reply = self._run(self.llm, msgs)
        history += [HumanMessage(content=user_text), AIMessage(content=reply)]
        return reply

    # -------------------------------------------------------------- #
    #  INTENT ROUTING                                                  #
    # -------------------------------------------------------------- #
    def route(self, text: str) -> str:
        """
        Return the agent name best suited for this input:
        web | daily_weather | daily_time | daily_calc |
        file | file_create | music | system_open | system_install | chat
        """
        t = text.lower()

        # music
        if re.search(r"\b(play|stream|put on|queue up|music|song|playlist|"
                     r"lofi|chill|hip hop|jazz|rock|podcast)\b", t):
            if re.search(r"\b(play|stream|put on|queue|listen|hear)\b", t):
                return "music"

        # music controls
        if re.search(r"\b(next song|skip track|pause music|stop music|"
                     r"resume music|now playing|volume \d)\b", t):
            return "music"

        # system - open app
        if re.search(r"\b(open|launch|start|fire up)\b", t) and \
                re.search(r"\b(spotify|chrome|firefox|discord|vscode|notepad|"
                          r"explorer|terminal|powershell|steam|obs|vlc)\b", t):
            return "system_open"

        # system - install
        if re.search(r"\b(install|download and install)\b", t):
            return "system_install"

        # vscode
        if re.search(r"\b(vscode|vs code|visual studio code|cursor)\b", t):
            return "vscode"

        if any(w in t for w in ("search", "look up", "find info", "browse",
                                  "http://", "https://", "www.", "news about")):
            return "web"

        if re.search(r"\bweather\b", t):
            return "daily_weather"

        if re.search(r"\b(time|date|day|today)\b", t):
            return "daily_time"

        if (re.search(r"\d", t) and
                any(w in t for w in ("calculat", "compute", "convert",
                                      "how many", "how much", "what is",
                                      "percent", "%", " + ", " - ", " * ", " / "))):
            return "daily_calc"

        if any(w in t for w in ("read file", "open file", "check file",
                                  "show file", "what's in")) or \
                re.search(r"\b\w+\.(py|js|ts|txt|md|json|yaml|html|css|csv|log|sh)\b", t):
            return "file"

        if any(w in t for w in ("create file", "make file", "new file", "write file",
                                  "create folder", "make folder", "mkdir")):
            return "file_create"

        return "chat"