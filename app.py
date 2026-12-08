import json
import re
import io
import streamlit as st
from pypdf import PdfReader
from google import genai
from google.genai import types
from gtts import gTTS

st.set_page_config(
    page_title="StudyMate AI",
    page_icon="📚",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
    .main {background: #f7f9fc;}
    .block-container {padding-top: 2rem; padding-bottom: 3rem;}
    .hero {
        padding: 1.5rem 1.7rem; border-radius: 18px;
        background: linear-gradient(120deg, #172554, #2563eb);
        color: white; margin-bottom: 1.2rem;
    }
    .hero h1 {color: white; margin-bottom: .25rem;}
    .hero p {color: #e5edff; margin-bottom: 0;}
    .small-note {color: #64748b; font-size: .9rem;}
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="hero">
  <h1>📚 StudyMate AI</h1>
  <p>Your personal study assistant — chat with PDFs, listen to audio lessons, and test your knowledge.</p>
</div>
""", unsafe_allow_html=True)

# ---------- Helpers ----------
def get_api_key():
    key = ""
    try:
        key = st.secrets.get("GEMINI_API_KEY", "")
    except Exception:
        pass
    return key or st.session_state.get("manual_api_key", "")

def get_client():
    key = get_api_key()
    if not key:
        return None
    return genai.Client(api_key=key)

def extract_pdf(uploaded_file):
    reader = PdfReader(uploaded_file)
    pages = []
    for page_number, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        if text.strip():
            pages.append(f"[Page {page_number}]\n{text.strip()}")
    return "\n\n".join(pages), len(reader.pages)

def ask_gemini(prompt, temperature=0.3):
    client = get_client()
    if client is None:
        raise RuntimeError("Gemini API key is missing. Add it in the sidebar.")
    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
        config=types.GenerateContentConfig(temperature=temperature),
    )
    return response.text or "The AI did not return text. Please try again."

def clean_json(text):
    text = re.sub(r"^```(?:json)?\s*", "", text.strip(), flags=re.I)
    text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        text = text[start:end + 1]
    return json.loads(text)

def require_document():
    if not st.session_state.get("pdf_text"):
        st.warning("Upload a PDF in the sidebar to get started.")
        return False
    return True

# ---------- Sidebar ----------
with st.sidebar:
    st.header("⚙️ Setup")
    st.caption("1. Add your Gemini API key")
    manual_key = st.text_input(
        "Gemini API key",
        type="password",
        value=st.session_state.get("manual_api_key", ""),
        help="For local testing only. On Streamlit Cloud, use App settings → Secrets.",
    )
    if manual_key:
        st.session_state.manual_api_key = manual_key

    st.divider()
    st.caption("2. Upload your study material")
    pdf_file = st.file_uploader("Choose a PDF file", type=["pdf"])
    if pdf_file is not None:
        try:
            if st.session_state.get("uploaded_name") != pdf_file.name:
                with st.spinner("Reading your PDF..."):
                    pdf_text, page_count = extract_pdf(pdf_file)
                if not pdf_text.strip():
                    st.error("No selectable text was found. This may be a scanned PDF.")
                else:
                    st.session_state.pdf_text = pdf_text[:100000]
                    st.session_state.uploaded_name = pdf_file.name
                    st.session_state.page_count = page_count
                    st.session_state.chat_history = []
                    st.success(f"Loaded {pdf_file.name}")
        except Exception as e:
            st.error(f"Could not read this PDF: {e}")

    if st.session_state.get("pdf_text"):
        st.success(f"📄 {st.session_state.uploaded_name}")
        st.caption(f"{st.session_state.page_count} pages • Text extracted")
        if st.button("Remove current PDF", use_container_width=True):
            for key in ["pdf_text", "uploaded_name", "page_count", "chat_history",
                        "audio_bytes", "quiz_data", "flashcards"]:
                st.session_state.pop(key, None)
            st.rerun()

    st.divider()
    st.caption("Get a Gemini API key from Google AI Studio:")
    st.markdown("[Google AI Studio](https://aistudio.google.com/apikey)")

# ---------- Main app ----------
if not get_api_key():
    st.info("👈 Add your Gemini API key in the sidebar. Then upload a PDF.")
elif not st.session_state.get("pdf_text"):
    st.info("👈 Upload a PDF in the sidebar to begin.")
else:
    st.caption(f"Working with: **{st.session_state.uploaded_name}**")
    tab_chat, tab_audio, tab_quiz = st.tabs([
        "💬 Chat with PDF", "🎧 Audio Overview", "🧠 Quiz & Flashcards"
    ])

    document_text = st.session_state.pdf_text

    # Feature 1: Chat with PDF
    with tab_chat:
        st.subheader("Ask questions about your document")
        st.write("Ask something from your uploaded PDF. Answers are based on the document.")
        if "chat_history" not in st.session_state:
            st.session_state.chat_history = []

        for item in st.session_state.chat_history:
            with st.chat_message(item["role"]):
                st.markdown(item["content"])

        question = st.chat_input("Example: Explain the main topic in simple words...")
        if question:
            st.session_state.chat_history.append({"role": "user", "content": question})
            with st.chat_message("user"):
                st.markdown(question)
            with st.chat_message("assistant"):
                with st.spinner("Finding an answer in your PDF..."):
                    history_text = "\n".join(
                        f'{m["role"].upper()}: {m["content"]}'
                        for m in st.session_state.chat_history[-8:]
                    )
                    prompt = f"""
You are StudyMate AI, a careful study assistant.
Answer the student's question using ONLY the source material below.
If the answer is not in the source, clearly say: "I could not find this information in the uploaded PDF."
Use simple, student-friendly English. Keep the answer organized.
When possible, mention the page number shown in the source labels.
Do not invent page references.

SOURCE MATERIAL:
{document_text}

RECENT CONVERSATION:
{history_text}

Answer the latest user question. Include page references when supported.
"""
                    try:
                        answer = ask_gemini(prompt)
                    except Exception as e:
                        answer = f"Sorry, something went wrong: {e}"
                    st.markdown(answer)
            st.session_state.chat_history.append({"role": "assistant", "content": answer})

    # Feature 2: Audio Overview
    with tab_audio:
        st.subheader("Turn your PDF into an audio lesson")
        st.write("Gemini creates a two-speaker, podcast-style script. Text-to-speech converts it into an MP3.")
        audio_style = st.selectbox(
            "Choose audio lesson style",
            ["Friendly conversation", "Exam revision", "Beginner explanation"],
        )
        if st.button("🎙️ Generate Audio Overview", type="primary"):
            with st.spinner("Creating your audio lesson. This may take a little time..."):
                prompt = f"""
Create an engaging podcast-style audio lesson based only on this study document.
Style: {audio_style}.
Write a dialogue between two hosts named Alex and Sam.
Explain the most important ideas accurately in simple English.
Include a short introduction, clear explanations, examples where useful, and a short recap.
Do not mention information that is not supported by the document.
Aim for about 500-700 words. Output only the spoken dialogue.
DOCUMENT:
{document_text}
"""
                try:
                    script = ask_gemini(prompt, temperature=0.5)
                    audio_buffer = io.BytesIO()
                    gTTS(text=script, lang="en", slow=False).write_to_fp(audio_buffer)
                    st.session_state.audio_bytes = audio_buffer.getvalue()
                    st.session_state.audio_script = script
                except Exception as e:
                    st.error(f"Could not generate audio: {e}")

        if st.session_state.get("audio_bytes"):
            st.success("Your audio overview is ready!")
            st.audio(st.session_state.audio_bytes, format="audio/mp3")
            st.download_button(
                "⬇️ Download audio lesson (MP3)",
                data=st.session_state.audio_bytes,
                file_name="studymate_audio_overview.mp3",
                mime="audio/mpeg",
            )
            with st.expander("Read the audio script"):
                st.write(st.session_state.audio_script)

    # Feature 3: Quiz and Flashcards
    with tab_quiz:
        st.subheader("Practice what you have learned")
        left, right = st.columns(2)
        with left:
            number_questions = st.selectbox("Number of MCQs", [5, 10, 15], index=0)
        with right:
            difficulty = st.selectbox("Difficulty", ["Beginner", "Intermediate", "Advanced"])

        if st.button("📝 Generate MCQ Quiz", type="primary"):
            with st.spinner("Preparing your quiz..."):
                prompt = f"""
Create exactly {number_questions} multiple-choice questions from the document.
Difficulty: {difficulty}.
Return valid JSON only in this exact structure:
{{
  "questions": [
    {{
      "question": "Question text",
      "options": ["A. option", "B. option", "C. option", "D. option"],
      "answer": "A. option",
      "explanation": "Short explanation based on the document"
    }}
  ]
}}
The answer must exactly match one of the four options. Do not add markdown fences.
DOCUMENT:
{document_text}
"""
                try:
                    result = clean_json(ask_gemini(prompt, temperature=0.2))
                    st.session_state.quiz_data = result.get("questions", [])
                    st.session_state.quiz_answers = {}
                except Exception as e:
                    st.error(f"Could not create quiz: {e}")

        questions = st.session_state.get("quiz_data", [])
        if questions:
            st.markdown("### Your quiz")
            for i, q in enumerate(questions):
                st.markdown(f"**Q{i+1}. {q.get('question', '')}**")
                options = q.get("options", [])
                selected = st.radio(
                    "Choose one answer:",
                    options,
                    key=f"quiz_answer_{i}",
                    index=None,
                    label_visibility="collapsed",
                )
                if selected:
                    st.session_state.quiz_answers[i] = selected

            if st.button("Check my answers"):
                correct = 0
                for i, q in enumerate(questions):
                    selected = st.session_state.quiz_answers.get(i)
                    is_correct = selected == q.get("answer")
                    if is_correct:
                        correct += 1
                    if is_correct:
                        st.success(f"Q{i+1}: Correct!")
                    else:
                        st.error(f"Q{i+1}: Your answer: {selected or 'Not answered'}")
                        st.write(f"**Correct answer:** {q.get('answer')}")
                    st.caption(f"Explanation: {q.get('explanation', '')}")
                st.metric("Your score", f"{correct} / {len(questions)}")

        st.divider()
        st.markdown("### Flashcards")
        if st.button("🗂️ Generate Flashcards"):
            with st.spinner("Creating flashcards..."):
                prompt = f"""
Create 8 useful study flashcards from the document.
Return valid JSON only:
{{"cards":[{{"front":"Question or term","back":"Clear short answer"}}]}}
Do not add markdown fences.
DOCUMENT:
{document_text}
"""
                try:
                    result = clean_json(ask_gemini(prompt, temperature=0.2))
                    st.session_state.flashcards = result.get("cards", [])
                except Exception as e:
                    st.error(f"Could not create flashcards: {e}")

        cards = st.session_state.get("flashcards", [])
        if cards:
            for i, card in enumerate(cards):
                with st.expander(f"Card {i+1}: {card.get('front', 'Question')}"):
                    st.write(card.get("back", ""))

st.divider()
st.markdown(
    "<p class='small-note'>StudyMate AI is an educational project inspired by document-based AI study tools. "
    "Always verify important answers against your original course material.</p>",
    unsafe_allow_html=True,
)
