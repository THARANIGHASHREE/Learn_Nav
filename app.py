import streamlit as st
import os

from database import init_db
from auth import signup, login
from utils import (
    run_agent_sync,
    concatenate_messages,
    sanitize_learning_path_text,
    extract_days_and_questions,
    save_history_record,
    load_history,
    export_to_pdf,
    load_progress,
    save_progress
)

# -----------------------------
# INIT DATABASE
# -----------------------------
init_db()

# -----------------------------
# PAGE CONFIG
# -----------------------------
st.set_page_config(
    page_title="AI-Powered Learning Path Generator",
    page_icon="🤖",
    layout="wide"
)

# -----------------------------
# SESSION STATE
# -----------------------------
if "user_id" not in st.session_state:
    st.session_state.user_id = None
if "username" not in st.session_state:
    st.session_state.username = None
if "is_generating" not in st.session_state:
    st.session_state.is_generating = False
if "progress" not in st.session_state:
    st.session_state.progress = 0.0
if "current_step" not in st.session_state:
    st.session_state.current_step = ""

# =====================================================
# 🔐 AUTHENTICATION
# =====================================================
if st.session_state.user_id is None:
    st.title("🔐 Login / Sign Up")

    tab1, tab2 = st.tabs(["Login", "Sign Up"])

    with tab1:
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")

        if st.button("Login"):
            uid = login(username, password)
            if uid:
                st.session_state.user_id = uid
                st.session_state.username = username
                st.success("Login successful!")
                st.rerun()
            else:
                st.error("Invalid username or password")

    with tab2:
        new_user = st.text_input("New Username")
        new_pass = st.text_input("New Password", type="password")

        if st.button("Create Account"):
            if signup(new_user, new_pass):
                st.success("Account created! Please login.")
            else:
                st.error("Username already exists")

    st.stop()

# =====================================================
# 🧠 MAIN APP
# =====================================================
st.sidebar.markdown(f"👤 Logged in as **{st.session_state.username}**")

if st.sidebar.button("Logout"):
    st.session_state.user_id = None
    st.session_state.username = None
    st.rerun()

st.sidebar.header("Configuration")

google_api_key = st.sidebar.text_input(
    "Google AI Studio API Key",
    type="password",
    help="Paste your Gemini API key here"
)

st.title("🤖 AI-Powered Learning Path Generator")

# -----------------------------
# USER GOAL INPUT
# -----------------------------
st.header("🎯 Enter Your Learning Goal")

user_goal = st.text_input(
    "What do you want to learn?",
    placeholder="Example: I want to learn Power BI in 7 days"
)

progress_bar = st.progress(0.0)
status_box = st.empty()

def update_progress(msg: str):
    st.session_state.current_step = msg

    if "Setting up" in msg:
        st.session_state.progress = 0.2
    elif "Generating" in msg:
        st.session_state.progress = 0.6
    elif "complete" in msg.lower():
        st.session_state.progress = 1.0
        st.session_state.is_generating = False

    progress_bar.progress(st.session_state.progress)
    status_box.info(msg)

# -----------------------------
# GENERATE LEARNING PATH
# -----------------------------
if st.button("Generate Learning Path", type="primary", disabled=st.session_state.is_generating):

    if not google_api_key:
        st.error("Please enter your Google AI Studio API key.")
        st.stop()

    if not user_goal:
        st.warning("Please enter a learning goal.")
        st.stop()

    try:
        st.session_state.is_generating = True
        st.session_state.progress = 0.0
        status_box.empty()

        result = run_agent_sync(
            google_api_key=google_api_key,
            user_goal=user_goal,
            progress_callback=update_progress
        )

        st.header("📘 Your Learning Path")

        raw_text = concatenate_messages(result)
        clean_text = sanitize_learning_path_text(raw_text)

        st.session_state["last_generated_text"] = clean_text
        st.markdown(clean_text)

        # -----------------------------
        # DAY-WISE TRACKING
        # -----------------------------
        day_items = extract_days_and_questions(clean_text)
        progress_data = load_progress(user_goal)

        for idx, item in enumerate(day_items, start=1):
            day_key = f"day_{idx}"
            completed = progress_data.get(day_key, {}).get("completed", False)

            with st.expander(f"{item['day_title']} – {item['topic']}", expanded=completed):
                st.write(f"🔗 {item['video_link']}")
                done = st.checkbox("Mark as completed", value=completed, key=day_key)

                if done != completed:
                    progress_data[day_key] = {
                        "completed": done,
                        "topic": item["topic"]
                    }
                    save_progress(user_goal, progress_data)

                st.markdown("**Practice Questions (10)**")
                for i, q in enumerate(item["questions"], start=1):
                    st.write(f"{i}. {q}")

        save_history_record({
            "user_id": st.session_state.user_id,
            "goal": user_goal,
            "content": clean_text
        })

        update_progress("Learning path generation complete!")

    except Exception as e:
        st.session_state.is_generating = False
        st.error(f"An error occurred: {e}")

# -----------------------------
# PDF EXPORT
# -----------------------------
st.divider()
if st.button("📄 Export to PDF"):
    content = st.session_state.get("last_generated_text")

    if not content:
        st.warning("Generate a learning path first.")
    else:
        ok, path = export_to_pdf(
            title="Learning Path",
            content=content,
            output_dir=os.path.join(os.path.dirname(__file__), "exports")
        )

        if ok:
            with open(path, "rb") as f:
                st.download_button(
                    label="⬇️ Download PDF",
                    data=f,
                    file_name=os.path.basename(path),
                    mime="application/pdf"
                )
        else:
            st.error(path)


# -----------------------------
# HISTORY
# -----------------------------
st.divider()
st.header("📊 Analytics & History")

history = load_history()
if history:
    st.write(f"Total learning paths generated: {len(history)}")
    with st.expander("View History"):
        for h in reversed(history):
            st.markdown(f"**Goal:** {h['goal']}")
            st.text_area("Learning Path", h["content"], height=200)
else:
    st.info("No history yet.")
