
import streamlit as st
import streamlit.components.v1 as components
import json
import re
import time
from pypdf import PdfReader
from google import genai
from google.genai import types
from gtts import gTTS


# ---------------- PAGE CONFIGURATION ----------------

st.set_page_config(
    page_title="StudyMate AI",
    page_icon="📚",
    layout="wide",
    initial_sidebar_state="expanded"
)


# ---------------- CUSTOM DESIGN ----------------

st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

    html, body, [class*="css"] {
        font-family: 'Inter', sans-serif;
    }

    .stApp {
        background: linear-gradient(135deg, #f7f9ff 0%, #eef3ff 100%);
    }

    [data-testid="stSidebar"] {
        background: linear-gradient(180deg, #101b38 0%, #182b52 100%);
    }

    [data-testid="stSidebar"] * {
        color: #ffffff !important;
    }

    .hero {
        background: linear-gradient(120deg, #14264e, #3159a8);
        padding: 35px;
        border-radius: 22px;
        color: white;
        margin-bottom: 25px;
        box-shadow: 0 10px 30px rgba(30, 55, 110, 0.15);
    }

    .hero h1 {
        color: white;
        font-size: 36px;
        font-weight: 800;
        margin-bottom: 8px;
    }

    .hero p {
        color: #dce7ff;
        font-size: 16px;
    }

    .feature-card {
        background: white;
        border: 1px solid #e4eaff;
        border-radius: 18px;
        padding: 22px;
        min-height: 150px;
        box-shadow: 0 5px 18px rgba(40, 60, 110, 0.06);
    }

    .feature-card h3 {
        color: #18346c;
        font-size: 19px;
    }

    .feature-card p {
        color: #65718a;
        font-size: 14px;
    }

    .section-title {
        color: #18346c;
        font-size: 25px;
        font-weight: 800;
        margin-top: 15px;
    }

    .success-box {
        background: #e9f8ef;
        border-left: 5px solid #24a35a;
        padding: 14px;
        border-radius: 10px;
        color: #176b39;
        margin: 12px 0;
    }

    .stButton > button {
        border-radius: 10px;
        border: none;
        background: linear-gradient(100deg, #3159a8, #5279d3);
        color: white;
        font-weight: 600;
        padding: 10px 20px;
        transition: 0.2s;
    }

    .stButton > button:hover {
        background: linear-gradient(100deg, #203e80, #4165bd);
        color: white;
        border: none;
    }

    div[data-testid="stFileUploader"] {
        background: white;
        padding: 15px;
        border: 1px dashed #9aaddd;
        border-radius: 14px;
    }

    .small-note {
        color: #78839a;
        font-size: 13px;
    }
</style>
""", unsafe_allow_html=True)


# ---------------- SESSION STATE ----------------

defaults = {
    "pdf_text": "",
    "pdf_name": "",
    "chat_history": [],
    "quiz_questions": [],
    "quiz_answers": {},
    "flashcards": [],
    "audio_file": None
}

for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


# ---------------- GEMINI CONNECTION ----------------

def get_api_key():
    try:
        return st.secrets.get("GEMINI_API_KEY", "")
    except Exception:
        return ""


def get_client():
    api_key = get_api_key() or st.session_state.get("manual_api_key", "")

    if not api_key:
        return None

    return genai.Client(api_key=api_key)


def ask_gemini(prompt, temperature=0.3):
    client = get_client()

    if client is None:
        raise RuntimeError(
            "Gemini API key is missing. Add your key in the sidebar."
        )

    for attempt in range(3):
        try:
            response = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=temperature
                )
            )

            answer = response.text

            if not answer:
                raise RuntimeError("Gemini returned an empty response.")

            return answer

        except Exception as e:
            error_message = str(e)

            temporary_error = any(
                word in error_message.upper()
                for word in [
                    "503",
                    "UNAVAILABLE",
                    "429",
                    "RESOURCE_EXHAUSTED",
                    "500",
                    "INTERNAL"
                ]
            )

            if temporary_error and attempt < 2:
                time.sleep(2 ** (attempt + 1))
                continue

            raise RuntimeError(
                f"Gemini API error: {error_message}"
            )


# ---------------- PDF PROCESSING ----------------

def extract_pdf_text(uploaded_file):
    reader = PdfReader(uploaded_file)

    pages = []

    for page in reader.pages:
        text = page.extract_text()

        if text:
            pages.append(text)

    return "\n".join(pages)


def get_document_context():
    return st.session_state.pdf_text[:30000]


# ---------------- AI FEATURES ----------------

def chat_with_pdf(question):
    prompt = f"""
You are StudyMate AI, a friendly university study assistant.

Answer the student's question using the PDF content below.

Instructions:
- Use simple English.
- Explain difficult concepts clearly.
- Use examples when helpful.
- If the answer is not in the PDF, say so honestly.
- Do not invent information.

PDF CONTENT:
{get_document_context()}

STUDENT QUESTION:
{question}

Give a clear and helpful answer.
"""

    return ask_gemini(prompt)


def generate_audio_script():
    prompt = f"""
Create an educational podcast-style audio script from this PDF.

Requirements:
- Use two speakers: Host 1 and Host 2.
- Explain the important concepts in simple English.
- Make the conversation natural and interesting.
- Include examples.
- Start with a short introduction.
- Finish with a short summary.
- Do not use markdown headings or bullet points.
- Keep the script suitable for a short study lesson.

PDF CONTENT:
{get_document_context()}
"""

    return ask_gemini(prompt, temperature=0.6)


def generate_quiz(number):
    prompt = f"""
Create exactly {number} multiple-choice questions from the PDF.

Return ONLY valid JSON in this format:

{{
  "questions": [
    {{
      "question": "Question text",
      "options": [
        "Option A",
        "Option B",
        "Option C",
        "Option D"
      ],
      "answer": 0,
      "explanation": "Simple explanation"
    }}
  ]
}}

Important:
- The answer must be the option's index: 0, 1, 2, or 3.
- Every question must have exactly four options.
- Questions must be based on the PDF.
- Make questions suitable for university students.
- Do not include markdown code blocks.

PDF CONTENT:
{get_document_context()}
"""

    response = ask_gemini(prompt)

    # Extract JSON even if the model adds extra text
    match = re.search(r"\{.*\}", response, re.DOTALL)

    if not match:
        raise ValueError("AI did not return valid quiz data. Please try again.")

    data = json.loads(match.group())

    questions = data.get("questions", [])

    if not questions:
        raise ValueError("No questions were generated.")

    for question in questions:
        if (
            len(question.get("options", [])) != 4
            or question.get("answer") not in [0, 1, 2, 3]
        ):
            raise ValueError("Quiz format was incorrect. Please generate again.")

    return questions


def generate_flashcards():
    prompt = f"""
Create 10 useful study flashcards from this PDF.

Return ONLY valid JSON in this format:

{{
  "flashcards": [
    {{
      "front": "Question or term",
      "back": "Short and simple explanation"
    }}
  ]
}}

Use simple English and focus on important concepts.

PDF CONTENT:
{get_document_context()}
"""

    response = ask_gemini(prompt)

    match = re.search(r"\{.*\}", response, re.DOTALL)

    if not match:
        raise ValueError("AI did not return valid flashcards.")

    data = json.loads(match.group())

    cards = data.get("flashcards", [])

    if not cards:
        raise ValueError("No flashcards were generated.")

    return cards


# ---------------- SIDEBAR ----------------

with st.sidebar:
    st.markdown("## 📚 StudyMate AI")
    st.caption("Your personal AI study partner")

    st.markdown("---")

    st.markdown("### 🔑 API Settings")

    if not get_api_key():
        api_key = st.text_input(
            "Gemini API Key",
            type="password",
            help="Your key is used to connect to the Gemini API."
        )

        if api_key:
            st.session_state.manual_api_key = api_key

        st.caption("Your key is not displayed on the screen.")
    else:
        st.success("Gemini API key loaded.")

    st.markdown("---")

    st.markdown("### 📄 Upload Your Notes")

    uploaded_file = st.file_uploader(
        "Choose a PDF file",
        type=["pdf"]
    )

    if uploaded_file is not None:
        if uploaded_file.name != st.session_state.pdf_name:
            with st.spinner("Reading your PDF..."):
                try:
                    extracted_text = extract_pdf_text(uploaded_file)

                    if not extracted_text.strip():
                        st.error(
                            "No readable text found. This PDF may be scanned."
                        )
                    else:
                        st.session_state.pdf_text = extracted_text
                        st.session_state.pdf_name = uploaded_file.name
                        st.session_state.chat_history = []
                        st.session_state.quiz_questions = []
                        st.session_state.quiz_answers = {}
                        st.session_state.flashcards = []
                        st.session_state.audio_file = None

                        st.success("PDF uploaded successfully!")

                except Exception as e:
                    st.error(f"PDF error: {e}")

    if st.session_state.pdf_text:
        st.markdown("---")
        st.markdown("### 📘 Current Document")
        st.write(f"**{st.session_state.pdf_name}**")
        st.caption(
            f"{len(st.session_state.pdf_text):,} characters extracted"
        )

        if st.button("🗑️ Remove PDF", use_container_width=True):
            st.session_state.pdf_text = ""
            st.session_state.pdf_name = ""
            st.session_state.chat_history = []
            st.session_state.quiz_questions = []
            st.session_state.quiz_answers = {}
            st.session_state.flashcards = []
            st.session_state.audio_file = None
            st.rerun()

    st.markdown("---")
    st.caption("StudyMate AI | Learn smarter, not harder.")


# ---------------- MAIN DASHBOARD ----------------

st.markdown("""
<div class="hero">
    <h1>📚 Welcome to StudyMate AI</h1>
    <p>Your intelligent study partner. Upload your notes, ask questions,
    listen to lessons, and test your knowledge.</p>
</div>
""", unsafe_allow_html=True)


# Feature cards

col1, col2, col3 = st.columns(3)

with col1:
    st.markdown("""
    <div class="feature-card">
        <h3>💬 Chat with PDF</h3>
        <p>Ask questions and understand your study material with AI.</p>
    </div>
    """, unsafe_allow_html=True)

with col2:
    st.markdown("""
    <div class="feature-card">
        <h3>🎧 Audio Overview</h3>
        <p>Turn your study notes into an educational audio lesson.</p>
    </div>
    """, unsafe_allow_html=True)

with col3:
    st.markdown("""
    <div class="feature-card">
        <h3>🧠 Quiz & Flashcards</h3>
        <p>Practice questions and remember important concepts.</p>
    </div>
    """, unsafe_allow_html=True)


st.markdown('<div class="section-title">🚀 Your Study Workspace</div>',
            unsafe_allow_html=True)

if not st.session_state.pdf_text:
    st.info(
        "👈 Start by uploading a PDF from the sidebar. "
        "Your study tools will become available after uploading."
    )

else:
    st.markdown(
        f'<div class="success-box">✅ Your document '
        f'<b>{st.session_state.pdf_name}</b> is ready for study.</div>',
        unsafe_allow_html=True
    )

    tab1, tab2, tab3 = st.tabs([
        "💬 Chat with PDF",
        "🎧 Audio Overview",
        "🧠 Quiz & Flashcards"
    ])


    # ---------------- CHAT TAB ----------------

    with tab1:
        st.subheader("💬 Ask Questions About Your PDF")

        st.caption(
            "Ask anything related to your uploaded document."
        )

        for message in st.session_state.chat_history:
            with st.chat_message(message["role"]):
                st.markdown(message["content"])

        question = st.chat_input(
            "Ask a question about your study notes..."
        )

        if question:
            st.session_state.chat_history.append({
                "role": "user",
                "content": question
            })

            with st.chat_message("user"):
                st.markdown(question)

            with st.chat_message("assistant"):
                with st.spinner("StudyMate AI is thinking..."):
                    try:
                        answer = chat_with_pdf(question)
                        st.markdown(answer)

                        st.session_state.chat_history.append({
                            "role": "assistant",
                            "content": answer
                        })

                    except Exception as e:
                        st.error(str(e))


    # ---------------- AUDIO TAB ----------------

    with tab2:
        st.subheader("🎧 Audio Overview")

        st.write(
            "Convert your PDF into an educational podcast-style lesson."
        )

        st.info(
            "The AI creates a conversation-style script with two hosts. "
            "The generated audio uses one computer-generated voice."
        )

        if st.button("🎙️ Generate Audio Lesson"):
            with st.spinner(
                "Creating your audio lesson... This may take a little time."
            ):
                try:
                    script = generate_audio_script()

                    audio = gTTS(
                        text=script,
                        lang="en",
                        slow=False
                    )

                    audio_buffer = __import__("io").BytesIO()
                    audio.write_to_fp(audio_buffer)
                    audio_buffer.seek(0)

                    st.session_state.audio_file = audio_buffer.getvalue()

                    st.success("Your audio lesson is ready!")

                except Exception as e:
                    st.error(f"Audio generation failed: {e}")

        if st.session_state.audio_file:
            st.markdown("### ▶️ Your Audio Lesson")

            st.audio(
                st.session_state.audio_file,
                format="audio/mp3"
            )

            st.download_button(
                "⬇️ Download Audio",
                data=st.session_state.audio_file,
                file_name="StudyMate_Audio_Lesson.mp3",
                mime="audio/mpeg"
            )


    # ---------------- QUIZ AND FLASHCARDS TAB ----------------

    with tab3:
        st.subheader("🧠 Test Your Knowledge")

        quiz_tab, flashcard_tab = st.tabs([
            "📝 MCQ Quiz",
            "🗂️ Flashcards"
        ])


        # QUIZ

        with quiz_tab:
            st.write("Generate a multiple-choice quiz from your PDF.")

            number = st.selectbox(
                "Number of questions",
                [5, 10, 15, 20],
                index=1
            )

            if st.button("✨ Generate Quiz"):
                with st.spinner("Preparing your quiz..."):
                    try:
                        questions = generate_quiz(number)

                        st.session_state.quiz_questions = questions
                        st.session_state.quiz_answers = {}

                        st.success("Your quiz is ready!")

                    except Exception as e:
                        st.error(f"Quiz generation failed: {e}")

            if st.session_state.quiz_questions:
                st.markdown("---")
                st.markdown("### 📝 Your Quiz")

                for i, q in enumerate(st.session_state.quiz_questions):
                    st.markdown(f"**Q{i + 1}. {q['question']}**")

                    selected = st.radio(
                        "Choose your answer:",
                        q["options"],
                        key=f"quiz_question_{i}",
                        index=None
                    )

                    if selected is not None:
                        st.session_state.quiz_answers[i] = (
                            q["options"].index(selected)
                        )

                    st.markdown("")

                if st.button("✅ Submit Quiz"):
                    total = len(st.session_state.quiz_questions)
                    answered = len(st.session_state.quiz_answers)

                    if answered < total:
                        st.warning(
                            f"Please answer all questions. "
                            f"You answered {answered} out of {total}."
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

                        percentage = (score / total) * 100

                        st.markdown("---")
                        st.subheader("📊 Your Result")

                        st.metric(
                            "Your Score",
                            f"{score} / {total}"
                        )

                        st.progress(percentage / 100)

                        st.write(f"**Percentage: {percentage:.1f}%**")

                        if percentage >= 80:
                            st.success("Excellent work! 🎉")
                        elif percentage >= 50:
                            st.info("Good effort! Keep practicing.")
                        else:
                            st.warning(
                                "Keep learning. You can improve with practice!"
                            )

                        st.markdown("### 📖 Answer Explanations")

                        for i, q in enumerate(
                            st.session_state.quiz_questions
                        ):
                            correct = q["answer"]
                            chosen = st.session_state.quiz_answers[i]

                            if chosen == correct:
                                st.success(
                                    f"Q{i + 1}: Correct — "
                                    f"{q['options'][correct]}"
                                )
                            else:
                                st.error(
                                    f"Q{i + 1}: Incorrect. Correct answer: "
                                    f"{q['options'][correct]}"
                                )

                            st.write(q.get("explanation", ""))


        # FLASHCARDS

        with flashcard_tab:
            st.write(
                "Generate question-and-answer flashcards "
                "to remember important concepts."
            )

            if st.button("🗂️ Generate Flashcards"):
                with st.spinner("Creating your flashcards..."):
                    try:
                        st.session_state.flashcards = generate_flashcards()
                        st.success("Flashcards are ready!")

                    except Exception as e:
                        st.error(f"Flashcard generation failed: {e}")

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


# ---------------- FOOTER ----------------

st.markdown("---")

st.markdown("""
<div style="text-align:center; padding:15px; color:#77839b;">
    <b>StudyMate AI</b> · Your Personal AI Study Partner<br>
    <small>Built with Python, Streamlit and Google Gemini</small>
</div>
""", unsafe_allow_html=True)
