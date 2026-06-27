# Agentic AI System

An Agentic AI pipeline built without LangChain or CrewAI.

## Features

- Multi-agent architecture
- Task decomposition
- Async execution
- Dependency-aware batching
- Streaming output using SSE
- Retry mechanism
- Failure simulation
- Ollama support
- FastAPI backend
- Interactive UI

---

## Architecture

User
↓

Planner

↓

Retriever Agent

↓

Analyzer Agent

↓

Writer Agent

↓

Validator Agent

↓

Streaming Results

---

## Technologies

- Python
- FastAPI
- AsyncIO
- Ollama
- Llama 3
- HTML/CSS/JS

---

## Run

```bash
python3 -m venv venv

source venv/bin/activate

pip install -r requirements.txt

uvicorn app:app --reload
```

Open

```
http://localhost:8000
```

---

## Failure Recovery

The Retriever intentionally fails on its first attempt.

Retry logic automatically retries with exponential backoff.

---

## Manual batching

Tasks are grouped manually according to dependency level.

No LangChain.

No CrewAI.

No AutoGen.

---

## Example Query

```
Research Tesla's AI strategy,
compare it with OpenAI,
write a LinkedIn post,
validate the report.
```
