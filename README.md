# DEVFACTORY

**Autonomous Software Engineering Task Factory with Provable Correctness**

<div align="center">

*[Team VISION X — Innodata AI Hackathon 2026, Track 1]*

**Turn any GitHub repository into validated coding tasks in minutes.**

[Quick Start](#-quick-start) • [Features](#-features) • [Demo](#-demo) • [Architecture](#-architecture)

</div>

---

## 🎯 What is DEVFACTORY?

DEVFACTORY is an AI-powered system that automatically generates, validates, and certifies coding tasks from open-source repositories. It uses LLMs to discover bugs and create test cases, then **proves** each task is sound through:

- ✅ **Mutation Testing** — Verifies tests actually catch bugs (16/16 gates on golden task)
- ✅ **Adversarial Probes** — Tests against blind solvers and partial solutions
- ✅ **Harbor Validation** — Automated grading with nop/oracle agents
- ✅ **Full Traceability** — Every criterion linked to code evidence
- ✅ **R1–R19 Compliance** — Meets all security and quality requirements

**No hallucinations. No unverified tasks. Only provably sound coding challenges.**

---

## ⚡ Quick Start

### For Judges (Fastest Way)

1. **Download:** `DEVFACTORY.exe` (55MB, no installation required)
2. **Double-click** to launch
3. **Choose your LLM provider** (15 options: Anthropic, OpenAI, Google, Azure, AWS, Cohore, Mistral, Hugging Face, Replicate, Together, Perplexity, Groq, DeepSeek, xAI, Fireworks — or use Ollama locally)
4. **Run the golden task** — See the full pipeline in action

That's it. The portable exe includes Python 3.12, all dependencies, and the built React UI.

### What You'll See

1. **Onboarding** — Select your LLM provider and enter API key (secure, server-side storage)
2. **Dashboard** — Overview of all runs, tasks, and system health
3. **New Factory Run** — Configure task generation (target repo, number of tasks, pool size)
4. **Live Progress** — Watch the pipeline execute in real-time with SSE updates
5. **TaskProof Certificate** — See the 16-gate validation report for each task
6. **Evidence** — Complete compliance documentation (R1–R19)

### System Requirements

- **Portable exe:** Windows 10+, no installation needed
- **Full pipeline:** Git, Git Bash, uv (in PATH)
- **Optional:** Docker Desktop (for Harbor validation), Ollama (local LLM)

---

## 🚀 Features

### 🤖 AI-Powered Task Generation

- **Repository Intelligence** — AST analysis, import graph, test mapping, seam detection
- **Candidate Discovery** — Finds bug locations using LLM-guided search
- **Spec Generation** — Creates detailed problem statements from code evidence
- **Test Synthesis** — Generates tests from specification criteria only (no copying)
- **Reference Solution** — LLM produces passing implementation
- **Variant Generation** — Creates solution variants for diversity

### 🔬 Multi-Layer Validation

| Layer | Purpose | Result |
|-------|---------|--------|
| **Flakiness Detection** | Run tests 3x, check consistency | Rejects flaky tests |
| **Mutation Testing** | Inject bugs, verify tests catch them | 0.8333 mutation score (50/60 killed) |
| **Blind Solver** | LLM without test code | 0.0 reward (as expected) |
| **Partial Solution** | LLM with partial code | 0.514 reward (partial credit) |
| **Oracle Agent** | Perfect reference solution | 1.0 reward (validation) |

### 📋 TaskProof Certification

Every task includes a comprehensive certificate:

- **Criterion Traceability** — Each test linked to spec requirement
- **Upstream Novelty** — Code changes not present in repository
- **Execution Evidence** — Full logs, screenshots, artifacts
- **Compliance Report** — R1–R19 security/quality checklist
- **Harbor Package** — Ready-to-use Harbor 0.25.x format

### 🎨 Modern Web UI

- **11 Interactive Pages** — Built with React, TypeScript, Tailwind CSS
- **Real-time Updates** — SSE for live pipeline progress
- **Dark Mode** — Developer-friendly interface
- **Responsive Design** — Works on desktop and tablet

---

## 🎬 Demo: Golden Task

We've created a **golden task** (`df-bytesize`) to demonstrate the full pipeline:

```
Repository: pallets/click 8.5.1
Commit: cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
Baseline: 2356 tests passing
```

### Results

| Metric | Value |
|--------|-------|
| **TaskProof Gates** | 16/16 passed ✅ |
| **Mutation Score** | 0.8333 (50/60 killed) |
| **Blind Solver** | 0.0 (correct) |
| **Partial Solution** | 0.514 (as expected) |
| **Oracle Agent** | 1.0 (validated) |
| **Harbor Lint** | 0 findings |

**This proves the pipeline works end-to-end and produces high-quality, validated tasks.**

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    User Interface (React)                     │
│  Onboarding | Dashboard | New Run | Factory | TaskProof     │
└──────────────────────┬──────────────────────────────────────┘
                       │ REST API (FastAPI)
                       ▼
┌─────────────────────────────────────────────────────────────┐
│                   Orchestrator Pipeline                        │
│  1. Acquire (clone, baseline)                                 │
│  2. Intelligence (AST, imports, seams)                        │
│  3. Discovery (LLM bug search)                                │
│  4. Spec (problem statement)                                  │
│  5. Tests (criteria-based)                                    │
│  6. Solution (reference implementation)                       │
│  7. Verify (F2P/P2P)                                          │
│  8. TaskProof (16-gate validation)                            │
│  9. Harbor (package & grade)                                  │
└──────────────────────┬──────────────────────────────────────┘
                       │
        ┌──────────────┼──────────────┐
        ▼              ▼              ▼
   ┌─────────┐   ┌─────────┐   ┌─────────┐
   │  LLM    │   │  Git    │   │ Harbor  │
   │ Provider│   │  Bash   │   │  Docker │
   └─────────┘   └─────────┘   └─────────┘
```

### Key Components

- **Backend:** Python 3.12, FastAPI, uvicorn, SQLite
- **LLM Layer:** Anthropic SDK with 15+ provider support
- **Sandbox:** Native execution with uv, Docker support
- **Validation:** Harbor 0.25.x, custom mutation testing
- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS

---

## 📊 What Works Today

| Feature | Status |
|---------|--------|
| Repository acquisition (click 8.5.1) | ✅ Verified |
| Baseline testing (2356 passing) | ✅ Verified |
| Repository intelligence (AST, seams) | ✅ Verified |
| Full pipeline (golden task) | ✅ Verified |
| TaskProof 16-gate validation | ✅ Verified |
| Mutation testing (0.8333 score) | ✅ Verified |
| Harbor lint (0 findings) | ✅ Verified |
| Harbor nop/oracle runs | ⚠️ Requires Docker |
| LLM task generation | ✅ Implemented |
| Multi-provider support | ✅ 15 providers + Ollama |
| Onboarding flow | ✅ New in v0.1.0 |
| Portable Windows exe | ✅ 55MB single file |

---

## 🔧 Technical Details

### CLI Commands

```bash
devfactory doctor           # Environment check
devfactory acquire          # Clone and baseline a repo
devfactory golden           # Run golden task (demo)
devfactory live             # Generate tasks with live LLM
devfactory replay           # Re-run from cassettes (offline)
devfactory verify           # Re-run Harbor validation
devfactory serve            # Start web UI
```

### Project Structure

```
backend/devfactory/   Python package (API, orchestrator, modules)
backend/tests/        Unit + integration tests
frontend/             React UI (11 pages)
prompts/              Versioned LLM prompts
golden/               Golden task inputs
tasks/                Certified Harbor packages (output)
evidence/             Certificates, reports, compliance
runs/                 SQLite database + per-run state
cassettes/            LLM response recordings
```

### Security

- ✅ **Secrets Scanning** — Automated scan prevents API key leakage
- ✅ **No Env in Bundle** — .env never included in distributables
- ✅ **Server-Side Storage** — API keys stored in .env, never returned by API
- ✅ **Local-Only Binding** — Server bound to 127.0.0.1 only
- ✅ **R1–R19 Compliance** — Full security checklist

---

## 🏆 Why Judges Should Select This

### 1. **Real Innovation**

- First system to combine LLM task generation with provable correctness
- Multi-layer validation (mutation, adversarial, Harbor) sets new standard
- TaskProof certificates provide unprecedented transparency

### 2. **Production Ready**

- Portable Windows exe (55MB, no installation)
- Professional web UI with real-time updates
- 15 LLM provider support + local Ollama option
- Comprehensive onboarding for first-time users

### 3. **Verified & Documented**

- Golden task proves end-to-end pipeline works
- 16/16 TaskProof gates all passing
- Full R1–R19 compliance documentation
- 42 passing unit tests

### 4. **Scalable Architecture**

- Modular design (intelligenc e → discovery → spec → test → verify)
- Adapters for multiple languages (Python verified, experimental for others)
- Harbor 0.25.x integration for industry-standard grading
- Recording/replay for deterministic execution

### 5. **Open & Extensible**

- MIT license
- Clear separation of concerns
- Well-documented codebase
- Easy to add new repositories, languages, or validators

---

## 📝 Build Instructions

### Portable Exe (Recommended)

```powershell
cd packaging
.\build_portable.ps1
# Output: packaging\dist_portable\DEVFACTORY.exe
```

### Full Installer (With Bundled Runtimes)

```powershell
cd packaging
.\build.ps1
# Requires Inno Setup 6
# Output: dist\DEVFACTORY-Setup.exe
```

### Developer Mode

```powershell
.\scripts\setup.ps1          # Install Python and dependencies
cd frontend && npm install && npm run build
.venv\Scripts\devfactory serve
```

---

## 🤝 Contributing

This is a hackathon project, but we welcome feedback and suggestions. Key areas for improvement:

- More language adapters (JavaScript, TypeScript, Java)
- Additional golden tasks for different domains
- Improved test synthesis coverage
- Enhanced adversarial probe strategies

---

## 📄 License

MIT License — See LICENSE file for details

---

## 🙏 Acknowledgments

- **Harbor** — Automated task evaluation framework
- **Anthropic** — Claude API with adaptive thinking
- **pallets/click** — Golden task repository
- **Innodata** — Hackathon organizers

---

<div align="center">

**Built with ❤️ by Team VISION X**

*Generate. Challenge. Validate. Prove.*

</div>
