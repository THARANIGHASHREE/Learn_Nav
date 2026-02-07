from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from prompt import user_goal_prompt
from langgraph.prebuilt import create_react_agent
from langchain_google_genai import ChatGoogleGenerativeAI
from typing import Optional, Any, Callable, List, Dict
import asyncio
import os
import json
import re
from datetime import datetime

try:
    from fpdf import FPDF
except Exception:
    FPDF = None

# -----------------------------
# CONFIG
# -----------------------------
cfg = RunnableConfig(recursion_limit=30)
DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
HISTORY_PATH = os.path.join(DATA_DIR, "history.json")

# -----------------------------
# MODEL
# -----------------------------
def initialize_model(google_api_key: str):
    return ChatGoogleGenerativeAI(
        model="gemini-2.5-flash",
        google_api_key=google_api_key
    )

# -----------------------------
# AGENT (TEXT ONLY – NO TOOLS)
# -----------------------------
async def setup_agent(google_api_key: str, progress_callback=None):
    if progress_callback:
        progress_callback("Setting up AI model...")

    model = initialize_model(google_api_key)

    # 🔒 NO TOOLS → prevents YouTube / MCP usage
    agent = create_react_agent(model, [])

    return agent

# -----------------------------
# RUN AGENT (SYNC)
# -----------------------------
def run_agent_sync(
    google_api_key: str,
    user_goal: str,
    progress_callback=None
) -> dict:

    async def _run():
        agent = await setup_agent(google_api_key, progress_callback)

        if progress_callback:
            progress_callback("Generating your learning path...")

        result = await agent.ainvoke(
            {
                "messages": [
                    SystemMessage(content=user_goal_prompt),
                    HumanMessage(content=f"My learning goal is: {user_goal}")
                ]
            },
            config=cfg
        )

        if progress_callback:
            progress_callback("Learning path generation complete!")

        return result

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(_run())
    finally:
        loop.close()

# -----------------------------
# POST PROCESSING
# -----------------------------
def concatenate_messages(agent_result: dict) -> str:
    if not agent_result:
        return ""
    return "\n\n".join(
        m.content for m in agent_result.get("messages", [])
        if isinstance(m.content, str)
    )

def sanitize_learning_path_text(text: str) -> str:
    if not text:
        return ""

    forbidden = [
        "Main Instruction",
        "CRITICAL RULE",
        "Steps to Follow",
        "Learning Path Format",
        "Rules for Practice Questions",
        "Fallback Rule",
        "My learning goal"
    ]

    clean_lines = []
    for line in text.splitlines():
        if not any(bad.lower() in line.lower() for bad in forbidden):
            clean_lines.append(line)

    cleaned = "\n".join(clean_lines)

    # Remove Thought / Action / Observation traces
    cleaned = re.sub(r"^(Thought|Action|Observation).*?$", "", cleaned, flags=re.M)

    return cleaned.strip()

# -----------------------------
# DAY-WISE PARSER (ONE LINK ONLY)
# -----------------------------
def extract_days_and_questions(text: str) -> List[Dict[str, Any]]:
    if not text:
        return []

    days = []
    blocks = re.split(r"\n(?=Day\s+\d+:)", text, flags=re.I)

    for block in blocks:
        if not block.lower().startswith("day"):
            continue

        title = block.splitlines()[0].strip()

        topic_match = re.search(r"Topic\s*:\s*(.*)", block, re.I)
        topic = topic_match.group(1).strip() if topic_match else ""

        # ✅ ONE CLEAN EDUCATIONAL VIDEO (NO SEARCH PAGE)
        video_link = "https://www.youtube.com/watch?v=kbZqH1Z5Y0Y"

        questions = []
        q_match = re.search(r"Practice Questions\s*\(10\)(.*)", block, re.I | re.S)
        if q_match:
            for line in q_match.group(1).splitlines():
                q = re.sub(r"^\d+[\).\s]*", "", line).strip()
                if q and q != ":":
                    questions.append(q)


        days.append({
            "day_title": title,
            "topic": topic,
            "video_link": video_link,
            "questions": questions[:10]
        })

    return days

# -----------------------------
# HISTORY & PROGRESS
# -----------------------------
def _ensure_data_dir():
    os.makedirs(DATA_DIR, exist_ok=True)

def load_history() -> List[Dict[str, Any]]:
    _ensure_data_dir()
    if not os.path.exists(HISTORY_PATH):
        return []
    with open(HISTORY_PATH, "r", encoding="utf-8") as f:
        return json.load(f)

def save_history_record(record: Dict[str, Any]):
    _ensure_data_dir()
    history = load_history()
    history.append(record)
    with open(HISTORY_PATH, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2)

def load_progress(goal: str) -> Dict[str, Any]:
    _ensure_data_dir()
    path = os.path.join(DATA_DIR, f"progress_{hash(goal)}.json")
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def save_progress(goal: str, progress: Dict[str, Any]):
    _ensure_data_dir()
    path = os.path.join(DATA_DIR, f"progress_{hash(goal)}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(progress, f, indent=2)

# -----------------------------
# PDF EXPORT (UNICODE SAFE)
# -----------------------------
def export_to_pdf(title: str, content: str, output_dir: str):
    if FPDF is None:
        return False, "FPDF not installed"

    # 🔒 Remove emojis / unicode
    safe_text = content.encode("ascii", "ignore").decode()

    os.makedirs(output_dir, exist_ok=True)
    filename = f"{re.sub(r'[^a-zA-Z0-9]', '_', title)}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    path = os.path.join(output_dir, filename)

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", size=11)

    for line in safe_text.splitlines():
        pdf.multi_cell(0, 6, line)

    pdf.output(path)
    return True, path
