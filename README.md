# Campus Placement Assistant

Find campus placement drives by degree branch, minimum CGPA, and application deadline. Select a drive to ask about selection rounds or preparation and see the passages from its job description and placement notice.

The repository includes five fictional drives and their sample documents. Deadlines are relative to the demo date. The app runs locally, and the sample data is rebuilt into a temporary SQLite database at startup.

## Run the demo

Use Python 3.10 or later with SQLite FTS5 enabled. The web app uses Python's standard library. Document search works without a model or API key.

```sh
python -m campus_placement
```

Open [the local app](http://127.0.0.1:8000). Filter for **Bioengineering** with a CGPA of **6.98**. Select **Aster Analytics**, then ask **What are the interview rounds?** You will see the relevant notice and its source section. The demo starts in document excerpts mode.

## Enable generated answers

Install and start Ollama locally, and pull a model that supports structured JSON output. The app calls the Ollama chat API on the same computer. The first model download requires internet access. Ollama stays separate from the Python server. [Ollama chat API](https://docs.ollama.com/api/chat)

For example, with the Qwen 2.5 3B model installed locally:

```sh
ollama pull qwen2.5:3b
python -m campus_placement --model qwen2.5:3b
```

The app shows numbered source excerpts beside the generated answer. When the model is unavailable or returns invalid citation IDs, the app shows the matching excerpts. With no matching evidence, it can respond without calling the model.

```sh
python -m campus_placement --help
python -m unittest discover -s tests -v
```

## How it works

- **SQLite** selects eligible drives with parameterized SQL. A join table represents the branches accepted by each drive. The CGPA threshold and deadline day are inclusive.
- **SQLite FTS5** indexes source sections and ranks keyword matches with BM25. Retrieval stays within the chosen drive. [SQLite FTS5](https://sqlite.org/fts5.html)
- **Python** serves the interface and sends the selected excerpts and question to the optional local model. It checks that cited IDs correspond to the passages sent.

Each document in [`campus_placement/data/drives.json`](campus_placement/data/drives.json) has a title, type, and sections. To use another set of documents locally, add extracted text as titled sections in that file and restart the app. The bundled example uses text transcribed into JSON. The app does not include PDF upload or extraction.

## Interview preparation

The [RAG interview study guide](docs/RAG_INTERVIEW_GUIDE.md) explains the end-to-end flow, project motivation, tuning parameters, applications, and practice questions with answers.
