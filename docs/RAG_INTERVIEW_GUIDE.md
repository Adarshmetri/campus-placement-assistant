# RAG Interview Study Guide for the Campus Placement Assistant

Start by running the demo. Then practice explaining where each piece of the answer comes from. In this project, SQL decides which drives match the student's filters. Retrieval finds relevant passages in a selected drive's documents. An optional local language model turns those passages into a short answer with citations.

## What motivated the project

Students face two decisions before a campus interview. First, they need to know which drives they can still apply to. Then they need to know what to prepare for. The placement portal might have branch, CGPA, and deadline information, while round details are buried in a job description or a notice. Reading every document takes time, and mixing up two companies' requirements could lead to preparing for the wrong round.

Use this as a short interview answer and adapt it to your own experience.

> I chose this problem because a student has to make two decisions from different kinds of information. Eligibility is based on clear rules, so I used SQL for branch, CGPA, and deadline filters. Interview details are written in notices and job descriptions, so I used retrieval to find the relevant sections and a language model to turn them into an answer with sources. I scoped searches to the selected drive because a useful answer has to come from the right company's documents. I tested boundary cases such as a CGPA exactly at the cutoff, a deadline on the current day, and a question whose answer is missing.

For a recruiter, keep the story in this order. Describe **who had the problem**, **what made it difficult**, **why you chose each tool**, and **how you checked the result**. The demo uses fictional records, so describe your tests and observations when discussing outcomes.

## What RAG means

**Retrieval-Augmented Generation** starts by finding relevant material, then gives that material to a language model as context for answering a question. Think of an open-book exam. Retrieval finds the right pages, augmentation puts them on the desk alongside the question, and generation writes the answer using those pages. When the source document changes, you can refresh the index and retrieve the new text with the same model. [Original RAG paper](https://arxiv.org/abs/2005.11401)

The terms you should be able to say out loud are **retrieve**, **augment**, and **generate**. A plain SQL query can answer “which drives close this week?” A question like “what are the technical interview topics?” calls for finding text in documents. The app uses both paths.

## How the project works step by step

### Indexing before anyone asks

1. **Prepare the data.** Structured facts, such as the minimum CGPA and deadline, go into the drive tables. Text from job descriptions and placement notices goes into document records. Each document is tied to a specific drive.
2. **Chunk the documents.** A chunk is one piece of text you can retrieve on its own. The sample corpus is already divided into titled sections such as “Interview rounds” and “Online assessment format.” Each section becomes one chunk. The title and section heading are kept for citations. For a larger corpus, you could extract text from PDFs and group it by section, or split long sections into overlapping windows.
3. **Build the search index.** SQLite FTS5 indexes the headings and bodies. The project uses keyword matching and BM25 ranking, a relevance score based on which query words match and properties such as how common those words are. Heading matches get extra weight. [FTS5 and BM25](https://sqlite.org/fts5.html#the_bm25_function)

### Answering a student's question

1. **Filter drives.** With Bioengineering and a CGPA of 6.98, the demo shows two open drives. SQL checks branch membership, whether the CGPA meets the minimum, and whether the application date is still open. The student can also limit results to a chosen closing date.
2. **Retrieve evidence.** Select Aster Analytics and ask “What are the interview rounds?” Python sends the search terms and drive ID to SQLite. The search ranks matching sections and returns up to four by default. The top section is the Aster Analytics placement notice's “Interview rounds.”
3. **Augment the prompt.** In model mode, Python numbers the retrieved passages and sends them with the question. The prompt asks the model to use those passages, include citation numbers, and abstain if the evidence is insufficient or conflicting.
4. **Generate and show the answer.** The model can summarize the online assessment, technical interview, and HR interview from the notice. The app checks that the citation numbers exist among the retrieved passages and displays the corresponding source excerpts. In document excerpts mode you see those passages directly. [Ollama chat API](https://docs.ollama.com/api/chat)
5. **Handle missing evidence.** Try “What is the salary?” The sample documents contain no salary information. When the search returns no chunks, the app says it could not find an answer and skips the model call.

**One distinction worth memorizing.** A citation check proves the source ID exists. You still need to read the cited passage to verify that it supports the model's claim.

## RAG parameters and what they change

| Parameter | What it controls | What to say about this project |
|---|---|---|
| **Chunk size** | How much text is in one searchable passage. Small passages can be precise. Larger passages preserve more context. | One titled section per chunk. A very long section could be divided into smaller passages. |
| **Chunk overlap** | How much text is repeated across neighboring windows. It can preserve ideas at a split point, with extra storage and duplicate matches. | The samples use complete sections, so there is no configured overlap. |
| **Top-k** | The maximum number of retrieved passages. A larger value can bring in missing details and irrelevant material together. | Starts at **4**. Try `--top-k 2` and `--top-k 6` on the same questions and compare evidence coverage and noise. |
| **Metadata filter** | Which documents can participate in retrieval. | The selected drive ID restricts the search to the correct company's documents. |
| **Ranking and reranking** | Which passages appear highest. A reranker is an optional second scoring pass over the initial candidates. | BM25 ranks keyword matches and headings get extra weight. A larger corpus could benefit from a reranker after baseline evaluation. |
| **Search method and embeddings** | Keyword search matches words. Dense retrieval converts text to numeric vectors and compares them by similarity. | FTS5 provides a simple searchable baseline. Embeddings could help with paraphrases. A hybrid setup could combine both. |
| **Temperature** | How much sampling variation the model may use when generating an answer. | Defaults to **0.1** in model mode. It doesn't change which passages were retrieved or guarantee correctness. |
| **Context and output limits** | How much source text fits into the prompt and how long the model can continue. | The app limits the passage count and requests up to **450 generated tokens**. Larger sources need more careful context budgeting. |

To decide which parameter to tune, identify the failure first. When the right passage is absent, inspect the query wording, chunking, filters, and ranking. When the passage is present but the answer misstates it, inspect the prompt, model output, and citation support.

## How to evaluate the system

Create a small spreadsheet with a question, the expected drive, the expected answer, and the exact section that supports it. Include direct questions, paraphrases, questions that require both source types, and questions with no answer in the corpus. Add two drives with different round structures so that source mix-ups stand out.

- **Retrieval hit rate at k.** For each question with a labeled supporting passage, did any correct passage appear among the first k results? Average the hits across those questions.
- **Answer correctness.** Does the answer agree with the expected round order, duration, or preparation topic?
- **Citation support.** Can you trace each factual claim to the cited passage?
- **Abstention.** Does the assistant decline to answer when the relevant detail is missing, and does it still answer well-supported questions?
- **Latency.** Record retrieval and generation times separately if you benchmark the system.

The included automated checks cover branch, CGPA, and deadline boundaries, source scoping, missing evidence, API behavior, and citation validation with simulated model responses. A real model evaluation needs a run with your chosen Ollama model and labeled questions.

## Common interview questions

**Why use RAG here?** Interview rounds and dates can change. A document index lets the app retrieve the latest ingested notice and show the evidence behind an answer. Exact eligibility rules still come from SQL.

**Do you need a vector database for RAG?** No. Any retriever that finds relevant evidence can fill that role. This project uses keyword search with SQLite FTS5. A vector search is worth testing when students use wording that differs from the documents.

**What does Python do?** It loads source data, runs parameterized SQL, ranks and selects evidence through the database, calls the optional model, and returns the answer with its citations.

**Why restrict evidence by drive before generation?** Several companies can use the same words, such as “technical round,” and have different details. A drive filter prevents one company's notice from entering another company's prompt.

**How is this different from fine-tuning?** Fine-tuning changes model weights using training examples. RAG supplies relevant content at question time, so you can update the documents and rebuild their index independently of the model.

**Can RAG hallucinate?** Yes. Retrieval can find the wrong source, and a model can misread the right source. The drive filter, abstention behavior, and visible citations give you specific ways to manage and evaluate those failures.

**What would you improve next?** Add document versions and effective dates so that students can distinguish the latest notice from older instructions. Then measure how much semantic retrieval improves paraphrased queries over BM25.

## Where RAG is useful

- **Employee or campus policies.** Explain leave, reimbursements, or application procedures using the relevant policy section.
- **Support and troubleshooting.** Find an approved runbook for the product and version in a support ticket.
- **Compliance and audits.** Retrieve the policy clause or evidence passage associated with a requirement.
- **Technical documentation.** Answer questions using manuals, release notes, and API docs, with links to the supporting pages.

## Five minute rehearsal

1. Give the motivation answer in your own words in under a minute.
2. Demo Bioengineering and 6.98, then open Aster Analytics and ask for the rounds. Explain what SQL did and where the source excerpt came from.
3. Ask for salary to show what happens when evidence is missing.
4. Explain how **top-k** and **temperature** affect different parts of the system.
5. Finish with one measurable improvement, such as testing whether semantic search improves retrieval on ten paraphrased questions.
