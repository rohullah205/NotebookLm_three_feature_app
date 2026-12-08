# StudyMate AI

StudyMate AI is a student project inspired by Google NotebookLM. It uses Streamlit, Gemini AI, and PDF text extraction to help students study.

## Three main features

1. **Chat with PDF** — Ask questions about an uploaded PDF and receive answers grounded in the document, with page references where possible.
2. **Audio Overview** — Generate a two-host podcast-style script from the PDF and convert it into an MP3 audio lesson.
3. **Quiz & Flashcards** — Generate multiple-choice questions, check answers, view explanations, and create revision flashcards.

## Technologies

- Python
- Streamlit
- Google Gemini API (`google-genai`)
- pypdf
- gTTS
- GitHub
- Streamlit Community Cloud

## Run locally

1. Install Python 3.10 or newer.
2. Download or clone this repository.
3. Open a terminal in the project folder.
4. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

5. Start the app:

   ```bash
   streamlit run app.py
   ```

6. Enter your Gemini API key in the app sidebar and upload a PDF.

Get an API key from [Google AI Studio](https://aistudio.google.com/apikey).

## Deploy on Streamlit Community Cloud

1. Push `app.py`, `requirements.txt`, `README.md`, and `.gitignore` to a GitHub repository.
2. Open [Streamlit Community Cloud](https://share.streamlit.io/).
3. Sign in with GitHub and choose **Create app**.
4. Select your repository, branch, and `app.py`.
5. Deploy the app.
6. In the deployed app's settings, open **Secrets** and add:

   ```toml
   GEMINI_API_KEY = "paste-your-api-key-here"
   ```

7. Save and reboot the app.

**Important:** Never commit your API key to GitHub or share it publicly.

## Notes and limitations

- This version works best with text-based PDFs. Scanned PDFs may need OCR before upload.
- The audio feature generates a podcast-style script with Gemini and converts it to speech using gTTS. It is a basic single-voice audio version, not Google's exact NotebookLM multi-voice audio system.
- AI-generated answers and quizzes can contain mistakes. Check them against your original study material.
- Large PDFs are limited to the first 100,000 extracted characters in this starter version.
