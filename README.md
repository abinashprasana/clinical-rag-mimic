<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="static/brand/records-mark-motion-on-dark.svg">
  <img src="static/brand/records-mark-motion.svg" width="150" alt="Logo: a records folder shaped like a C, with a highlighted line that makes it an E">
</picture>

# Clinical Evidence Assistant

### Ask the chart. See the line it came from.

An agentic RAG assistant that answers questions about hospital discharge notes<br/>and links every sentence of the answer to its line in the note.

[![Live app](https://img.shields.io/badge/Live_app-Open_the_records_room-1E4A5C?style=for-the-badge&logo=vercel&logoColor=white)](https://clinical-rag-mimic-ecvl.vercel.app/)

[![Checks](https://img.shields.io/github/actions/workflow/status/abinashprasana/clinical-rag-mimic/eval.yml?branch=main&style=flat-square&label=checks&color=1E4A5C)](https://github.com/abinashprasana/clinical-rag-mimic/actions/workflows/eval.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-000000?style=flat-square&logo=flask&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-agent-1C3C3C?style=flat-square&logo=langchain&logoColor=white)
![FAISS](https://img.shields.io/badge/FAISS-vector_search-6E56CF?style=flat-square)
![Hugging Face](https://img.shields.io/badge/Hugging_Face-local_models-FFD21E?style=flat-square&logo=huggingface&logoColor=black)
![Gemini](https://img.shields.io/badge/Gemini-public_demo-4285F4?style=flat-square&logo=googlegemini&logoColor=white)
![Playwright](https://img.shields.io/badge/Playwright-Chrome_·_Firefox_·_WebKit-2EAD33?style=flat-square)
![axe](https://img.shields.io/badge/accessibility-axe_tested-663399?style=flat-square)
[![Dataset](https://img.shields.io/badge/Data-MIMIC--IV--Note_v2.2-0078D4?style=flat-square)](https://physionet.org/content/mimic-iv-note/)

[🎬 Live demo](#-live-demo) · [✨ What it does](#-what-it-does) · [🧠 How it works](#-how-it-works) · [📊 Results](#-results) · [🚀 Run it](#-run-it-yourself) · [📚 Documentation](#-documentation)

</div>

---

## 🎬 Live demo

**[clinical-rag-mimic-ecvl.vercel.app](https://clinical-rag-mimic-ecvl.vercel.app/)** needs no setup. Pick a folder, ask it something, and see the line behind the answer.

| Page | What's there |
|---|---|
| [`/`](https://clinical-rag-mimic-ecvl.vercel.app/) | A walk through a 1920s clinic records room that shows how a question gets answered, with answers and test results recorded from the system itself |
| [`/room`](https://clinical-rag-mimic-ecvl.vercel.app/room) | The workspace: a drawer of ten folders, the whole note, and your questions |
| [`/evidence`](https://clinical-rag-mimic-ecvl.vercel.app/evidence) | Every test result, with its range and the date it was measured |

> [!NOTE]
> The public site holds **ten made-up patients** and no real data. The agreement for the real notes doesn't allow showing them to other people, so they are only ever read on a local machine.

## 🎯 Why it exists

A discharge note can run to thousands of words, and the one line you need (a dose, a potassium value, why a drug was stopped) sits in one section of it. A general chatbot answers fluently, but it doesn't show where the answer came from, and when the note is silent it tends to fill the gap with something plausible. Keyword search finds the word and leaves you to read around it.

It's meant for people who pull facts out of clinical notes and then have to check them: informatics researchers, chart reviewers, and anyone building question answering over health records. **It doesn't diagnose or suggest treatment.**

## ✨ What it does

| | |
|---|---|
| 🔎 **Shows its source** | Each sentence links to the words in the note it rests on. If there's no such line, it says so |
| 🗂️ **One patient per answer** | If the question doesn't say who it's about, or describes someone other than the open folder, it asks |
| ✅ **Checks before it shows** | Numbers, drug names and every "no" are compared with the note. A draft that fails is replaced by a quote or a refusal |
| 🤐 **Admits what isn't there** | "That isn't in this folder" is a normal answer |
| 💊 **Knows a dose from a label** | A recorded dose comes from the note. A general dosing question goes to the FDA label (local version) |
| 🔒 **Keeps real notes at home** | Gemini is refused in code for any index that isn't the ten made-up notes, even with a key set |
| 🗣️ **Understands both kinds of reader** | "Any AC on board?" and "Are they on a blood thinner?" get the same fact. Hard words are explained under the answer |
| ♿ **Works for more people** | Keyboard, screen readers, 200% text, reduced motion, high contrast, day and evening light, phone to large screen |

## 🧠 How it works

**Two versions, one codebase.** Both choose the patient, check the answer and trace the evidence with the same code. They differ in who reads the notes and writes the draft.

```mermaid
flowchart LR
    subgraph Local["💻 Local version"]
        direction TB
        A1["Real notes or made-up notes"] --> A2["MiniLM + FAISS"] --> A3["FLAN-T5 writes the draft"] --> A4["Rules, then a local verifier model"]
    end
    subgraph Public["☁️ Public site on Vercel"]
        direction TB
        B1["Ten made-up notes"] --> B2["Gemini embeddings"] --> B3["Gemini writes the draft"] --> B4["The same rules"]
    end
    Local --> C["Answer with its lines highlighted"]
    Public --> C
```

**Before any question,** each note is split by section, every piece gets a line of context from its own note, and the result is embedded and indexed. Very short sections, such as most allergy lists, have a small index of their own.

**For each question,** an agent built on LangGraph (`agent/graph.py`) decides what to do:

```mermaid
flowchart TD
    Q["User question"] --> Route

    Route{"Route\n(local rules, or Gemini when the\nnotes are fabricated and a key is set)"}
    Route -->|about a patient| Note{"Which patient?"}
    Route -->|drug label question| Dosage["openFDA label lookup"]
    Route -->|too short to tell| Clarify["Ask a clarifying question"]
    Route -->|about the assistant| About["Fixed description"]

    Note -->|one fits| Retrieve["Top 5 passages of that note,\nplus up to 2 short sections"]
    Note -->|none named, none fits,\nor several fit| Clarify

    Retrieve --> Generate["Hybrid answering\n(lists and short sections quoted,\nthe rest by FLAN-T5)"]
    Dosage -->|label found| Card["FDA label card, word for word"]
    Dosage -->|no label| NoLabel["Says so; gives no dose"]

    Generate --> Reflect["Faithfulness check\n(rules, then a local verifier model)"]
    Reflect -->|supported| Respond["Response + cited passages"]
    Reflect -->|not supported| Quote{"A passage sentence\nanswers it?"}
    Quote -->|yes| Respond
    Quote -->|no| Refuse["Refusal, cites passages for review"]
```

The faithfulness check runs for every answer about a patient, and nothing that fails it is shown as an answer. MIMIC-IV-Note blanks out ages and most identifying text, so with real notes you'll usually open a folder by its admission number.

## 📊 Results

Forty new questions, written and saved before the rebuild started, then scored once on the rebuilt version. "Before" is the same project on 30 September 2026. Many of the questions target gaps I already knew about, so low "before" scores were expected. The "now" columns are the ones to judge. Five of the questions also served as safety tests during the rebuild; [without them](docs/evaluation.md#how-the-numbers-were-kept-honest) the public site gets 33 of 35 right instead of 38 of 40.

| | Local, before | Local, now | Public site, before | Public site, now |
|---|:---:|:---:|:---:|:---:|
| **Right answers** | 2 of 23 | **10 of 23** | 1 of 23 | **21 of 23** |
| **Says so when the note doesn't** | 4 of 5 | **5 of 5** | 3 of 5 | **5 of 5** |
| **Asks who, or uses the drug label** | 4 of 12 | **12 of 12** | 3 of 12 | **12 of 12** |

The checker was also tested on answers broken on purpose:

| Deliberate mistake | Caught |
|---|---|
| A number that isn't in the passages | 45 of 45 |
| An invented sentence | 86 of 86 |
| A drug added or swapped | 52 of 52 |
| "no" or "denies" removed | 18 of 18 |
| A number borrowed from elsewhere in the note | 35 of 45 |
| One word flipped, such as "improved" to "worsened" | 15 of 38 |

> [!IMPORTANT]
> **Read these with care.** The questions come from one person and cover ten short made-up notes. The local version is much weaker than the public one: its small model often picks the wrong list or gives up on a plain fact. Nobody medical has reviewed the answers. [A test written by outside people](evals/independent/PLAN.md) is prepared but hasn't been done yet. None of this shows that the system would be safe in a hospital.

All question sets, confidence intervals, retrieval comparisons, the poisoned-note test and the smoke test on real notes are in **[docs/evaluation.md](docs/evaluation.md)**.

## 🚀 Run it yourself

You need Python 3.12 and about 4 GB of free memory for the local models. The first run downloads them.

```bash
git clone https://github.com/abinashprasana/clinical-rag-mimic.git
cd clinical-rag-mimic
pip install -r requirements-local.txt
cp .env.local.example .env
```

**With the ten made-up notes** (no data access needed): set `OUTPUT_DIR=outputs_demo/` in `.env`, then

```bash
python app.py          # http://localhost:5000
```

**With the real notes:** get [MIMIC-IV-Note v2.2](https://physionet.org/content/mimic-iv-note/) from PhysioNet, which requires CITI training and a signed data use agreement. Put `discharge.csv.gz` at `mimic-iv-note-deidentified-free-text-clinical-notes-2.2/note/`, then

```bash
python train.py        # builds outputs/, which git ignores
python app.py
```

A [Gemini key](https://aistudio.google.com/apikey) in `.env` is optional and only used with the made-up notes. Never commit `.env`. To put your own copy online, see **[docs/deployment.md](docs/deployment.md)**.

### 🧪 Tests

```bash
python -m pytest -q                                  # Python
npm ci && npx playwright install && npx playwright test   # browser, Chrome's engine
BROWSERS=all npx playwright test                     # adds Firefox and WebKit
python -m evals.check_regression                     # fails if retrieval gets worse
```

GitHub runs the Python tests, the Chrome tests and the retrieval gate on every pull request and every push to `main`, with no secrets and no calls to Gemini.

## 🗂️ Project structure

```text
clinical-rag-mimic/
├── app.py            Flask app: pages, /notes and /ask, for both versions
├── train.py          Builds the index from the real notes
├── config.py         All settings, read from .env
├── agent/            LangGraph agent, faithfulness check, verifier, evidence lines
├── core/             Chunking, retrieval, patient choice, drug names, answer writing
├── demo/             The ten made-up notes and the public site's Gemini version
├── evals/            Question sets, scoring, stress tests and saved results
├── templates/        Landing page, workspace, test results
├── static/           Styles, scripts, fonts, artwork and logo
├── scripts/          Rebuild the drug list, the charts and the logo
├── tests/            Python and browser tests
└── docs/             The details behind this page
```

`requirements.txt` is only what the small public site needs. `requirements-local.txt` is the full set.

## 📚 Documentation

| | |
|---|---|
| 📊 [Evaluation](docs/evaluation.md) | Every test, how the numbers were kept honest, and where it still fails |
| ⚙️ [Pipeline reference](docs/pipeline.md) | Models, settings, prompt, preprocessing and why these models |
| ☁️ [Demo mode and deployment](docs/deployment.md) | The made-up notes, the public site and its rate limit |
| 🎨 [Logo](static/brand/RECORDS-LOGO.md) | The files and how to use them |

## 🔐 Data and privacy

| | |
|---|---|
| **Dataset** | MIMIC-IV-Note v2.2: 331,793 discharge notes from 145,914 patients at one hospital, Beth Israel Deaconess Medical Center |
| **Access** | Credentialed, through PhysioNet. Nothing from it is in this repository |
| **Local version** | Runs on the CPU. Real notes and everything derived from them stay in `outputs/`, are never listed by the app, and open only on the same computer |
| **The one outside call** | A drug label lookup sends openFDA the drug's name and nothing else |
| **Public site** | Sends your question to Gemini, so don't type anything about a real person |

Johnson, A., et al. (2023). *MIMIC-IV-Note: Deidentified free-text clinical notes* (version 2.2). PhysioNet. PhysioNet Credentialed Health Data License 1.5.0.

## 🙋 Author

**Abinash Prasana Selvanathan**

Drug names come from RxTerms and drug labels from openFDA. The artwork was made with AI image tools. The records room was inspired by the history of patient records, and the project has no connection to the Mayo Clinic.

⭐ If you found this useful, feel free to star the repo.
