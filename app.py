
import streamlit as st
import json
import re
import time
import io
from pypdf import PdfReader
from google import genai
from google.genai import types
from gtts import gTTS


# ================= PAGE CONFIG =================

st.set_page_config(
    page_title="StudyMate AI",
    page_icon="📚",
    layout="wide"
)


# ================= DESIGN =================

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

html, body, [class*="css"] {
    font-family: 'Inter', sans-serif;
}

.stApp {
    background: linear-gradient(135deg, #f5f7ff, #edf2ff);
}

[data-testid="stSidebar"] {
    background: #14213d;
}

[data-testid="stSidebar"] * {
    color: white !important;
}

.hero {
    background: linear-gradient(120deg, #14213d, #3159a8);
    padding: 35px;
    border-radius: 22px;
    color: white;
    margin-bottom: 25px;
}

.hero h1 {
    color: white;
    font-size: 36px;
    font-weight: 800;
}

.hero p {
    color: #dce7ff;
    font-size: 16px;
}

.feature-card {
    background: white;
    border: 1px solid #e2e8f5;
    border-radius: 18px;
    padding: 22px;
    min-height: 145px;
    box-shadow: 0 5px 18px rgba(40,60,110,.06);
}

.feature-card h3 {
    color: #18346c;
}

.feature-card p {
    color: #65718a;
    font-size: 14px;
}

.stButton button {
    background: linear-gradient(100deg,#3159a8,#5279d3);
    color: white;
    border: none;
    border-radius: 10px;
    font-weight: 600;
}

.stButton button:hover {
    color: white;
    border: none;
    background: #203e80;
}

.section-title {
    color: #18346c;
    font-size: 25px;
    font-weight: 800;
    margin-top: 20px;
}
</style>
""", unsafe_allow_html=True)


# ================= SESSION STATE =================

defaults = {
    "pdf_text": "",
    "pdf_name": "",
    "chat_history": [],
    "quiz_questions": [],
    "quiz_answers": {},
    "flashcards": [],
    "audio_file": None,
    "manual_api_key": ""
}

for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


# ================= GEMINI API =================

def get_api_key():
    try:
        return st.secrets.get("GEMINI_API_KEY", "")
    except Exception:
        return ""


def get_client():
    key = get_api_key() or st.session_state.manual_api_key

    if not key:
        return None

    return genai.Client(api_key=key)


def ask_gemini(prompt, temperature=0.3):

    client = get_client()

    if client is None:
        raise RuntimeError("Gemini API key is missing.")

    for attempt in range(3):

        try:
            response = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=temperature
                )
            )

            if not response.text:
                raise RuntimeError("Empty AI response.")

            return response.text

        except Exception as e:

            error = str(e).upper()

            temporary = any(
                code in error
                for code in [
                    "503",
                    "UNAVAILABLE",
                    "429",
                    "RESOURCE_EXHAUSTED",
                    "500",
                    "INTERNAL"
                ]
            )

            if temporary and attempt < 2:
                time.sleep(2 ** (attempt + 1))
                continue

            raise RuntimeError(str(e))


# ================= PDF PROCESSING =================

def extract_pdf_text(file):

    reader = PdfReader(file)
    pages = []

    for page in reader.pages:
        text = page.extract_text()

        if text:
            pages.append(text)

    return "\n".join(pages)


def get_document_context():
    return st.session_state.pdf_text[:30000]


# ================= CHAT WITH PDF =================

def chat_with_pdf(question):

    prompt = f"""
You are StudyMate AI, a helpful university study assistant.

Answer using the PDF below.

Instructions:
- Use simple English.
- Explain difficult concepts.
- Give examples when useful.
- If information is not in the PDF, say so.
- Do not invent information.

PDF:
{get_document_context()}

Question:
{question}
"""

    return ask_gemini(prompt)


# ================= AUDIO OVERVIEW =================

def generate_audio_script():

    prompt = f"""
Create a podcast-style educational conversation.

Use two speakers: Host 1 and Host 2.

Explain the important PDF concepts in simple English.
Include examples and a short summary.
Make the conversation natural and interesting.
Do not use markdown.

PDF:
{get_document_context()}
"""

    return ask_gemini(prompt, temperature=0.6)


# ================= QUIZ GENERATOR =================

def generate_quiz(number):

    prompt = f"""
Create exactly {number} MCQs from this PDF.

Return ONLY JSON:

{{
"questions": [
{{
"question": "Question text",
"options": ["A", "B", "C", "D"],
"answer": 0,
"explanation": "Simple explanation"
}}
]
}}

The answer must be an index from 0 to 3.
Every question must have exactly four options.

PDF:
{get_document_context()}
"""

    response = ask_gemini(prompt)

    match = re.search(r"\{.*\}", response, re.DOTALL)

    if not match:
        raise ValueError("Invalid quiz response.")

    data = json.loads(match.group())

    questions = data.get("questions", [])

    if not questions:
        raise ValueError("No questions generated.")

    for q in questions:
        if len(q.get("options", [])) != 4:
            raise ValueError("Invalid question options.")

        if q.get("answer") not in [0, 1, 2, 3]:
            raise ValueError("Invalid correct answer.")

    return questions


# ================= FLASHCARD GENERATOR =================

def generate_flashcards():

    prompt = f"""
Create exactly 10 flashcards from this PDF.

Return ONLY JSON:

{{
"flashcards": [
{{
"front": "What is cybersecurity?",
"back": "Protecting systems, networks and data."
}}
]
}}

Use simple English.
Focus on important university concepts.

PDF:
{get_document_context()}
"""

    # Try Gemini first
    try:

        response = ask_gemini(prompt)

        match = re.search(r"\{.*\}", response, re.DOTALL)

        if not match:
            raise ValueError("Invalid AI response.")

        data = json.loads(match.group())

        cards = data.get("flashcards", [])

        if cards:
            return cards

    except Exception:

        st.warning(
            "Gemini is busy. Using the backup flashcard generator."
        )

    # BACKUP GENERATOR
    text = get_document_context()

    sentences = re.split(r'(?<=[.!?])\s+', text)

    cards = []

    for sentence in sentences:

        sentence = sentence.strip()

        if len(sentence) > 45:

            cards.append({
                "front": "Explain this concept:",
                "back": sentence[:350]
            })

        if len(cards) >= 10:
            break

    if not cards:
        raise ValueError(
            "Not enough readable PDF text for flashcards."
        )

    return cards


# ================= SIDEBAR =================

with st.sidebar:

    st.markdown("# 📚 StudyMate AI")
    st.caption("Your Personal AI Study Partner")

    st.markdown("---")

    st.markdown("### 🔑 API Settings")

    if not get_api_key():

        api_key = st.text_input(
            "Gemini API Key",
            type="password"
        )

        if api_key:
            st.session_state.manual_api_key = api_key

    else:
        st.success("Gemini API connected!")

    st.markdown("---")

    st.markdown("### 📄 Upload Study PDF")

    uploaded_file = st.file_uploader(
        "Choose PDF",
        type=["pdf"]
    )

    if uploaded_file:

        if uploaded_file.name != st.session_state.pdf_name:

            with st.spinner("Reading PDF..."):

                try:

                    extracted = extract_pdf_text(uploaded_file)

                    if extracted.strip():

                        st.session_state.pdf_text = extracted
                        st.session_state.pdf_name = uploaded_file.name

                        st.session_state.chat_history = []
                        st.session_state.quiz_questions = []
                        st.session_state.quiz_answers = {}
                        st.session_state.flashcards = []
                        st.session_state.audio_file = None

                        st.success("PDF uploaded!")

                    else:
                        st.error("No readable text found in PDF.")

                except Exception as e:
                    st.error(f"PDF error: {e}")

    if st.session_state.pdf_text:

        st.markdown("---")
        st.write("📘 Current Document")
        st.write(st.session_state.pdf_name)

        if st.button("Remove PDF"):

            st.session_state.pdf_text = ""
            st.session_state.pdf_name = ""
            st.session_state.chat_history = []
            st.session_state.quiz_questions = []
            st.session_state.quiz_answers = {}
            st.session_state.flashcards = []
            st.session_state.audio_file = None

            st.rerun()

    st.markdown("---")
    st.caption("Learn smarter, not harder.")


# ================= MAIN DASHBOARD =================

st.markdown("""
<div class="hero">
<h1>📚 Welcome to StudyMate AI</h1>
<p>Your intelligent study partner. Upload notes, ask questions,
listen to lessons and test your knowledge.</p>
</div>
""", unsafe_allow_html=True)


# ================= FEATURE CARDS =================

col1, col2, col3 = st.columns(3)

with col1:
    st.markdown("""
    <div class="feature-card">
    <h3>💬 Chat with PDF</h3>
    <p>Ask questions and understand your study material.</p>
    </div>
    """, unsafe_allow_html=True)

with col2:
    st.markdown("""
    <div class="feature-card">
    <h3>🎧 Audio Overview</h3>
    <p>Convert your study notes into audio lessons.</p>
    </div>
    """, unsafe_allow_html=True)

with col3:
    st.markdown("""
    <div class="feature-card">
    <h3>🧠 Quiz & Flashcards</h3>
    <p>Practice questions and remember concepts.</p>
    </div>
    """, unsafe_allow_html=True)


st.markdown(
    '<div class="section-title">🚀 Your Study Workspace</div>',
    unsafe_allow_html=True
)


# ================= WORKSPACE =================

if not st.session_state.pdf_text:

    st.info("👈 Upload a PDF from the sidebar to start studying.")

else:

    st.success(
        f"Your document is ready: {st.session_state.pdf_name}"
    )

    tab1, tab2, tab3 = st.tabs([
        "💬 Chat with PDF",
        "🎧 Audio Overview",
        "🧠 Quiz & Flashcards"
    ])


    # ================= CHAT TAB =================

    with tab1:

        st.subheader("💬 Ask Questions")

        for message in st.session_state.chat_history:

            with st.chat_message(message["role"]):
                st.markdown(message["content"])

        question = st.chat_input(
            "Ask something about your PDF..."
        )

        if question:

            st.session_state.chat_history.append({
                "role": "user",
                "content": question
            })

            with st.chat_message("user"):
                st.markdown(question)

            with st.chat_message("assistant"):

                with st.spinner("Thinking..."):

                    try:

                        answer = chat_with_pdf(question)

                        st.markdown(answer)

                        st.session_state.chat_history.append({
                            "role": "assistant",
                            "content": answer
                        })

                    except Exception as e:
                        st.error(f"Chat error: {e}")


    # ================= AUDIO TAB =================

    with tab2:

        st.subheader("🎧 Audio Overview")

        st.write(
            "Create a podcast-style audio lesson from your PDF."
        )

        st.info(
            "The AI creates a two-host conversation script. "
            "The generated MP3 uses a single computer-generated voice."
        )

        if st.button("🎙️ Generate Audio Lesson"):

            with st.spinner("Creating audio lesson..."):

                try:

                    script = generate_audio_script()

                    audio = gTTS(
                        text=script,
                        lang="en",
                        slow=False
                    )

                    buffer = io.BytesIO()

                    audio.write_to_fp(buffer)

                    st.session_state.audio_file = buffer.getvalue()

                    st.success("Audio lesson created!")

                except Exception as e:
                    st.error(f"Audio error: {e}")

        if st.session_state.audio_file:

            st.markdown("### ▶️ Your Audio")

            st.audio(
                st.session_state.audio_file,
                format="audio/mp3"
            )

            st.download_button(
                "⬇️ Download MP3",
                data=st.session_state.audio_file,
                file_name="StudyMate_Lesson.mp3",
                mime="audio/mpeg"
            )


    # ================= QUIZ AND FLASHCARDS =================

    with tab3:

        quiz_tab, flashcard_tab = st.tabs([
            "📝 MCQ Quiz",
            "🗂️ Flashcards"
        ])


        # QUIZ

        with quiz_tab:

            st.subheader("📝 Practice MCQs")

            number = st.selectbox(
                "Choose number of questions",
                [5, 10, 15, 20],
                index=1
            )

            if st.button("✨ Generate Quiz"):

                with st.spinner("Generating quiz..."):

                    try:

                        st.session_state.quiz_questions = generate_quiz(
                            number
                        )

                        st.session_state.quiz_answers = {}

                        st.success("Quiz generated!")

                    except Exception as e:
                        st.error(f"Quiz error: {e}")

            if st.session_state.quiz_questions:

                st.markdown("---")

                for i, q in enumerate(
                    st.session_state.quiz_questions
                ):

                    st.markdown(
                        f"**Q{i + 1}. {q['question']}**"
                    )

                    selected = st.radio(
                        "Select your answer:",
                        q["options"],
                        key=f"question_{i}",
                        index=None
                    )

                    if selected is not None:

                        st.session_state.quiz_answers[i] = (
                            q["options"].index(selected)
                        )

                if st.button("✅ Submit Quiz"):

                    total = len(
                        st.session_state.quiz_questions
                    )

                    answered = len(
                        st.session_state.quiz_answers
                    )

                    if answered < total:

                        st.warning(
                            f"Answer all questions first: "
                            f"{answered}/{total}"
                        )

                    else:

                        score = 0

                        for i, q in enumerate(
                            st.session_state.quiz_questions
                        ):

                            if (
                                st.session_state.quiz_answers[i]
                                == q["answer"]
                            ):
                                score += 1

                        percentage = score / total * 100

                        st.markdown("---")
                        st.subheader("📊 Quiz Result")

                        st.metric(
                            "Your Score",
                            f"{score}/{total}"
                        )

                        st.progress(percentage / 100)

                        st.write(
                            f"Percentage: {percentage:.1f}%"
                        )

                        if percentage >= 80:
                            st.success("Excellent work! 🎉")

                        elif percentage >= 50:
                            st.info("Good effort! Keep practicing.")

                        else:
                            st.warning("Keep learning. You can improve!")

                        st.markdown("### 📖 Explanations")

                        for i, q in enumerate(
                            st.session_state.quiz_questions
                        ):

                            correct = q["answer"]
                            chosen = st.session_state.quiz_answers[i]

                            if chosen == correct:

                                st.success(
                                    f"Q{i + 1}: Correct!"
                                )

                            else:

                                st.error(
                                    f"Q{i + 1}: Correct answer: "
                                    f"{q['options'][correct]}"
                                )

                            st.write(
                                q.get("explanation", "")
                            )


        # FLASHCARDS

        with flashcard_tab:

            st.subheader("🗂️ Smart Flashcards")

            st.write(
                "Create flashcards to remember important concepts."
            )

            if st.button("✨ Generate Flashcards"):

                with st.spinner("Creating flashcards..."):

                    try:

                        st.session_state.flashcards = (
                            generate_flashcards()
                        )

                        st.success("Flashcards are ready!")

                    except Exception as e:

                        st.error(
                            f"Flashcard error: {e}"
                        )

            if st.session_state.flashcards:

                st.markdown("---")

                for i, card in enumerate(
                    st.session_state.flashcards
                ):

                    with st.expander(
                        f"📘 Card {i + 1}: {card['front']}"
                    ):

                        st.markdown("**Answer:**")

                        st.write(card["back"])


# ================= FOOTER =================

st.markdown("---")

st.markdown("""
<div style="text-align:center; padding:20px; color:#77839b;">
<b>StudyMate AI</b><br>
Your Personal AI Study Partner<br>
<small>Built with Python, Streamlit and Google Gemini</small>
</div>
""", unsafe_allow_html=True)
