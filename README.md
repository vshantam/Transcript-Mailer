# Transcript Template Builder

A small separated frontend/backend project that accepts pasted transcript text or uploaded `.txt`/`.docx` files, uses Azure OpenAI to extract structured minutes of meeting, and generates a copyable email template. The app does not send email.

## Project structure

```text
backend/
  app.py
  .env.example
frontend/
  index.html
  styles.css
  script.js
```

## Run the backend

Copy `backend/.env.example` to `backend/.env` or export matching environment variables first.

```bash
cd backend
python3 -m pip install -r requirements.txt
python3 app.py
```

The default API runs at `http://127.0.0.1:8000`. Update `API_BASE` in `frontend/script.js` if your backend uses a different port.

Swagger docs are available at `/docs` on the backend.

## Run the frontend

Open `frontend/index.html` in a browser, or serve it locally:

```bash
cd frontend
python3 -m http.server 5173
```

Then visit `http://127.0.0.1:5173`.

## Configure Azure OpenAI

```bash
export AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com/openai/v1
export AZURE_OPENAI_API_KEY=your-azure-openai-key
export AZURE_OPENAI_DEPLOYMENT_NAME=your-chat-deployment-name
export AZURE_OPENAI_MODEL_NAME=gpt-5.4-mini
export AZURE_OPENAI_EMBEDDING_DEPLOYMENT_NAME=your-embedding-deployment-name
export AZURE_OPENAI_EMBEDDING_MODEL_NAME=text-embedding-3-small
python3 backend/app.py
```

## API

`POST /summarize`

```json
{
  "transcript": "Your transcript text..."
}
```

`POST /generate-template`

```json
{
  "transcript": "Your transcript text...",
  "subject": "Transcript summary"
}
```

`POST /extract-transcript`

Send `multipart/form-data` with a file field named `file`. Supported uploads are `.txt` and `.docx`.

The template response includes Azure OpenAI-extracted `summary`, `key_points`, `action_items`, `decisions`, `risks`, `open_questions`, `topics`, `meeting`, `mom_items`, and an `email` object containing plain text and HTML template bodies.
