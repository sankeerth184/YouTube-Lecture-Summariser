
import streamlit as st
import sqlite3
import re
import requests
from datetime import datetime
from youtube_transcript_api import YouTubeTranscriptApi
from google import genai

# ---------------- PAGE CONFIG ----------------

st.set_page_config(
    page_title="YouTube Lecture Summariser",
    page_icon="🎓",
    layout="wide"
)

st.title("🎓 YouTube Lecture Summariser")
st.subheader("AI-Powered Lecture Notes Generator")
st.write("Convert long YouTube videos into short and useful study notes.")

# ---------------- GEMINI SETUP ----------------

try:
    client = genai.Client(
        api_key=st.secrets["GEMINI_API_KEY"]
    )
except Exception:
    client = None

# ---------------- DATABASE ----------------

def create_database():
    conn = sqlite3.connect("history.db")
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS videos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            url TEXT,
            summary TEXT,
            created_at TEXT
        )
    """)

    conn.commit()
    conn.close()


def save_history(title, url, summary):
    conn = sqlite3.connect("history.db")
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO videos (title, url, summary, created_at)
        VALUES (?, ?, ?, ?)
    """, (
        title,
        url,
        summary,
        datetime.now().strftime("%d-%m-%Y %H:%M")
    ))

    conn.commit()
    conn.close()


def get_history():
    conn = sqlite3.connect("history.db")
    cursor = conn.cursor()

    cursor.execute("""
        SELECT title, url, summary, created_at
        FROM videos
        ORDER BY id DESC
    """)

    data = cursor.fetchall()
    conn.close()
    return data


create_database()

# ---------------- VIDEO ID EXTRACTION ----------------

def get_video_id(url):
    patterns = [
        r"(?:v=)([a-zA-Z0-9_-]{11})",
        r"youtu\.be/([a-zA-Z0-9_-]{11})",
        r"youtube\.com/embed/([a-zA-Z0-9_-]{11})",
        r"youtube\.com/shorts/([a-zA-Z0-9_-]{11})"
    ]

    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)

    return None


# ---------------- VIDEO TITLE ----------------

def get_video_title(video_id):
    try:
        url = (
            "https://www.youtube.com/oembed"
            f"?url=https://www.youtube.com/watch?v={video_id}"
            "&format=json"
        )

        response = requests.get(url, timeout=10)
        response.raise_for_status()

        return response.json().get("title", "YouTube Lecture")

    except Exception:
        return "YouTube Lecture"


# ---------------- GET TRANSCRIPT ----------------

def get_transcript(video_id):
    api = YouTubeTranscriptApi()

    transcript = api.fetch(
        video_id,
        languages=["en", "hi", "te"]
    )

    transcript_data = []

    for item in transcript:
        transcript_data.append({
            "text": item.text,
            "start": item.start
        })

    return transcript_data


# ---------------- TIMESTAMP FORMAT ----------------

def format_time(seconds):
    seconds = int(seconds)
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60

    if hours:
        return f"{hours:02}:{minutes:02}:{secs:02}"

    return f"{minutes:02}:{secs:02}"


# ---------------- GENERATE AI NOTES ----------------

def generate_notes(transcript_data, title):

    transcript_text = ""

    for item in transcript_data:
        timestamp = format_time(item["start"])

        transcript_text += (
            f"[{timestamp}] {item['text']}\n"
        )

    # Limit input size
    transcript_text = transcript_text[:100000]

    prompt = f"""
You are an expert teacher and study notes creator.

Analyze this YouTube lecture.

VIDEO TITLE:
{title}

TRANSCRIPT:
{transcript_text}

Create the following sections in Markdown:

# 1. Short Summary
Explain the entire lecture in simple language.

# 2. Important Key Points
Give the most important points in bullet format.

# 3. Important Timestamps
Give 8 to 12 important timestamps.
Use the timestamps provided in the transcript.
Explain what is discussed at each timestamp.

# 4. Quiz Questions
Create exactly 8 multiple-choice questions.
Each question must have 4 options (A, B, C, D).
Give the correct answer and a short explanation.

# 5. One-Page Revision Sheet
Create a compact revision sheet containing:
- Important terms
- Definitions
- Key concepts
- Important facts
- Quick revision points

Use simple English.
Do not invent information that is not in the transcript.
Make the notes useful for students.
"""

    response = client.models.generate_content(
        model="gemini-3.8-flash",
        contents=prompt
    )

    return response.text


# ---------------- SIDEBAR ----------------

with st.sidebar:
    st.title("📚 Dashboard")

    st.write("YouTube Lecture Summariser")

    st.divider()

    st.subheader("🕘 Video History")

    history = get_history()

    if history:
        for title, url, summary, date in history:
            with st.expander(title):
                st.caption(date)
                st.markdown(summary)
                st.markdown(f"[Open YouTube Video]({url})")
    else:
        st.info("No video history available.")


# ---------------- MAIN APPLICATION ----------------

st.header("Enter YouTube Video")

youtube_url = st.text_input(
    "Paste YouTube video URL:",
    placeholder="https://www.youtube.com/watch?v=..."
)

if st.button("🚀 Generate Lecture Notes", type="primary"):

    if not youtube_url.strip():
        st.warning("Please enter a YouTube video link.")

    elif not get_video_id(youtube_url):
        st.error("Please enter a valid YouTube URL.")

    elif client is None:
        st.error(
            "Gemini API key is missing. "
            "Check your .streamlit/secrets.toml file."
        )

    else:
        video_id = get_video_id(youtube_url)

        try:
            with st.spinner("Getting video transcript..."):

                title = get_video_title(video_id)

                transcript_data = get_transcript(video_id)

                if not transcript_data:
                    st.warning(
                        "No transcript is available for this video."
                    )
                    st.stop()

            st.success("Transcript extracted successfully!")

            with st.expander("📄 View Transcript"):
                for item in transcript_data:
                    st.write(
                        f"[{format_time(item['start'])}] "
                        f"{item['text']}"
                    )

            with st.spinner(
                "Gemini AI is preparing your lecture notes..."
            ):

                notes = generate_notes(
                    transcript_data,
                    title
                )

            # Save generated notes
            save_history(
                title,
                youtube_url,
                notes
            )

            st.session_state["notes"] = notes
            st.session_state["title"] = title

            st.success("Your lecture notes are ready!")

        except Exception as e:
            error_message = str(e)

            if (
                "TranscriptsDisabled" in error_message
                or "NoTranscriptFound" in error_message
                or "VideoUnavailable" in error_message
            ):
                st.error(
                    "Sorry! This video does not have an "
                    "accessible transcript. Please try another video."
                )
            else:
                st.error(f"Something went wrong: {e}")


# ---------------- DISPLAY RESULTS ----------------

if "notes" in st.session_state:

    st.divider()

    st.header(
        "📝 " + st.session_state["title"]
    )

    st.markdown(st.session_state["notes"])

    st.divider()

    # Download notes
    st.download_button(
        label="⬇️ Download Notes as Markdown",
        data=st.session_state["notes"],
        file_name="lecture_notes.md",
        mime="text/markdown"
    )

    st.success("Happy Learning! 🎓")
