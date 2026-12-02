"""
Tool-using ReAct agent: Thought -> Action -> Observation -> ... -> Final Answer.
Tools: web_search (DuckDuckGo), calculator (safe math), read_file (local workspace folder).

Console mode:  python agent.py "What is 15% of 2480 plus sqrt(144)?"
"""
import ast
import math
import operator as op
import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

load_dotenv()

WORKSPACE = Path(__file__).parent / "workspace"
WORKSPACE.mkdir(exist_ok=True)
READABLE_EXT = {".txt", ".csv", ".md", ".json"}


# ---------------------------------------------------------------- tools
def web_search(query: str) -> str:
    try:
        from ddgs import DDGS
    except ImportError:                                  # older package name
        from duckduckgo_search import DDGS
    results = DDGS().text(query, max_results=5)
    if not results:
        return "No results found."
    return "\n".join(f"- {r.get('title')}: {r.get('body')} ({r.get('href')})" for r in results)


_OPS = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv,
        ast.Pow: op.pow, ast.Mod: op.mod, ast.FloorDiv: op.floordiv}
_NAMES = {k: getattr(math, k) for k in ("sqrt", "sin", "cos", "tan", "log", "log10", "exp", "floor", "ceil")}
_NAMES.update(pi=math.pi, e=math.e, abs=abs, round=round)


def _eval(n):
    if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
        return n.value
    if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
        a, b = _eval(n.left), _eval(n.right)
        if isinstance(n.op, ast.Pow) and abs(b) > 1000:
            raise ValueError("exponent too large")
        return _OPS[type(n.op)](a, b)
    if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
        return -_eval(n.operand) if isinstance(n.op, ast.USub) else _eval(n.operand)
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _NAMES:
        return _NAMES[n.func.id](*[_eval(a) for a in n.args])
    if isinstance(n, ast.Name) and n.id in _NAMES and not callable(_NAMES[n.id]):
        return _NAMES[n.id]
    raise ValueError("unsupported expression")


def calculator(expression: str) -> str:
    expr = expression.strip().replace("^", "**").replace(",", "")
    return str(_eval(ast.parse(expr, mode="eval").body))


def list_workspace_files():
    return sorted(f.name for f in WORKSPACE.iterdir() if f.is_file() and f.suffix.lower() in READABLE_EXT)


def read_file(name: str) -> str:
    name = name.strip().strip("\"'")
    if name.lower() in ("", "list", "."):
        files = list_workspace_files()
        return "Files: " + ", ".join(files) if files else "The workspace folder is empty."
    path = (WORKSPACE / name).resolve()
    if WORKSPACE.resolve() not in path.parents:          # block ../ tricks
        return "Access denied: only files inside the workspace folder can be read."
    if not path.is_file() or path.suffix.lower() not in READABLE_EXT:
        return f"File not found or unsupported type. Available: {', '.join(list_workspace_files())}"
    return path.read_text(encoding="utf-8", errors="replace")[:4000]


TOOLS = {
    "web_search": (web_search, "Search the web for current information. Input: a search query."),
    "calculator": (calculator, "Evaluate a math expression, e.g. 0.15*2480 + sqrt(144). Input: the expression only."),
    "read_file": (read_file, "Read a local text/CSV file from the workspace. Input: file name, or 'list' to see files."),
}

SYSTEM = """You are a research agent. Solve the question step by step, using tools when needed.

Tools:
{tools}

Use EXACTLY this format:
Thought: your reasoning about what to do next
Action: one tool name from [{names}]
Action Input: the input for the tool
(then STOP and wait. The system replies with "Observation: ...")

Repeat Thought/Action/Action Input as needed. When you know the answer, write:
Thought: I now know the final answer
Final Answer: the answer for the user

Rules: never invent an Observation. Use the calculator for any arithmetic. Use web_search for anything current."""


# ---------------------------------------------------------------- agent loop
def get_llm(provider: str):
    if provider == "openai":
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"), temperature=0)
    from langchain_google_genai import ChatGoogleGenerativeAI
    return ChatGoogleGenerativeAI(model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"), temperature=0)


def text_of(msg) -> str:
    c = getattr(msg, "content", msg)
    if isinstance(c, str):
        return c
    return "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in c)


def run_tool(name: str, arg: str) -> str:
    if name not in TOOLS:
        return f"Unknown tool '{name}'. Available tools: {', '.join(TOOLS)}"
    try:
        return str(TOOLS[name][0](arg))[:1500]
    except Exception as e:
        return f"Tool error: {e}"


def run_agent(question: str, provider: str = "gemini", max_steps: int = 6, llm=None):
    """Generator that yields events: thought, action, observation, final."""
    llm = llm or get_llm(provider)
    tools_text = "\n".join(f"- {n}: {d}" for n, (_, d) in TOOLS.items())
    msgs = [SystemMessage(content=SYSTEM.format(tools=tools_text, names=", ".join(TOOLS))),
            HumanMessage(content=f"Question: {question}")]

    for _ in range(max_steps):
        text = text_of(llm.invoke(msgs)).strip().split("\nObservation:")[0].strip()
        thought = re.search(r"Thought:\s*(.*?)(?=\n\s*(?:Action|Final Answer):|\Z)", text, re.S)
        final = re.search(r"Final Answer:\s*(.*)", text, re.S)
        act = re.search(r"Action:\s*(.+?)\s*\n\s*Action Input:\s*(.*)", text, re.S)

        if thought and thought.group(1).strip():
            yield {"type": "thought", "text": thought.group(1).strip()}
        if act and (not final or act.start() < final.start()):
            name, arg = act.group(1).strip(), act.group(2).strip().strip("\"'")
            yield {"type": "action", "tool": name, "input": arg}
            obs = run_tool(name, arg)
            yield {"type": "observation", "text": obs}
            msgs += [AIMessage(content=text), HumanMessage(content=f"Observation: {obs}")]
            continue
        yield {"type": "final", "text": final.group(1).strip() if final else text}
        return
    yield {"type": "final", "text": "I could not finish within the step limit. Try a simpler question."}


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "What is 15% of 2480 plus the square root of 144?"
    print(f"Question: {q}\n")
    for ev in run_agent(q, os.getenv("PROVIDER", "gemini")):
        label = {"thought": "Thought", "action": "Action", "observation": "Observation", "final": "FINAL ANSWER"}[ev["type"]]
        body = f"{ev['tool']}({ev['input']})" if ev["type"] == "action" else ev["text"]
        print(f"{label}: {body}\n")
