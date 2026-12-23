# Khaleghi Boxing Club — Django Web Application

[![Django](https://img.shields.io/badge/Django-6.x-0C4B33)](https://www.djangoproject.com/)
[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](#license)

A complete web application for a **boxing club and academy**: it develops boxers on a **structured
curriculum**, tracks test results, generates **AI training and nutrition plans** that a coach reviews
and approves, and benchmarks every boxer against **international readiness factors and Olympic
records**. The interface is Persian (RTL) with a boxing palette (steel black, blood red, championship gold).

**[فارسی: توضیحات کامل](README.fa.md)**

![Home page](screenshots/home.png)

## Features

- **Academy & terms:** 5 general terms + 5 specialised terms. In the specialised terms a boxer picks the
  **general** (no competition) or **championship** branch. Every term has its own tests and scoring.
- **Per-boxer account:** profile, current term, coach, all test results and a progress view.
- **Strengths & weaknesses:** each test as a percentage of the international standard, with a clear state.
- **AI training & nutrition plans:** an automatic draft from the test results, edited and **approved by the coach**,
  then shown to the boxer.
- **Compare & path to the Olympics:** general and boxing-specific readiness factors, Olympic references,
  the gap on each element and an **estimated time to reach** it.
- **Class timetable & online registration:** each session has a coach, level and live capacity.
- **Online shop:** categories, search, cart and checkout (demo payment).
- **Content:** scientific and analytical articles, a **boxing news** feed updated from the admin,
  **documents** (e.g. judging rules) and a **feedback** section.
- **AI chat:** a floating button and a dialog.

## Project structure

```
boxing-academy/
  config/            Django settings and URLs
  accounts/          Custom user, roles (boxer/coach/manager) and boxer profile
  academy/           Terms, tests, scores and benchmark references
  training/          Training & nutrition plans + the AI plan service
  schedule/          Class timetable and enrolment
  shop/              Store, cart and orders
  content/           Articles, news, documents and feedback
  chat/              Chat assistant
  templates/         RTL templates
  static/            CSS and JS
```

## Quick start (local)

```bash
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo      # sample data
python manage.py runserver
```

Open `http://127.0.0.1:8000/` in your browser.

### Demo accounts

| Role | Username | Password |
|---|---|---|
| Boxer | `boxer` | `demo12345` |
| Coach | `coach` | `demo12345` |
| Manager (admin) | `manager` | `demo12345` |

Admin panel: `/admin/`

## AI: LLM + RAG at zero or near-zero cost

- **RAG is fully local and free:** an index is built over the site's own articles, documents, news, terms
  and tests (no vector service, no key).
- **LLM with two interchangeable options:** a local **Ollama** model (zero cost) or any OpenAI-compatible
  endpoint on a **free tier** (Groq / OpenRouter / Google Gemini) via environment variables.
- If the model is slow or offline, the answer comes from RAG itself (an extractive passage), so the chat
  never breaks.
- The key stays on the server and never reaches the browser.
- Full deploy and model setup: [DEPLOY.md](DEPLOY.md)
- Olympic and international figures here are **sample data** (`is_sample_data`) and must be replaced with
  verified, up-to-date official sources.

## Chat assistant

The chat uses the same LLM + RAG chain and, when the local model is slow, returns the extractive RAG answer.

## Tech stack

| Layer | Technology |
|---|---|
| Backend | Django (Python) |
| Database | SQLite (dev), switchable to PostgreSQL |
| Frontend | Django templates, HTML/CSS/JS, RTL |
| AI | Server-side call to a model API (real version) |

## License

Released under the **MIT License**.

## Author

**Roxana Khaleghi** — [github.com/roxanakhaleghi67](https://github.com/roxanakhaleghi67)

## Coach-centric plans and the digital twin

- **AI draft, coach decides.** Only a coach can generate a plan; the coach adds a comment and approves it. The athlete sees a plan only after approval (otherwise only the coach sees it).
- **Digital twin.** Each athlete gets a live model from their tests and connected phone/watch, with what-if scenarios, a neon 3D view and critical-state alerts.
- **Channels.** An athlete links their profile to a Telegram bot (link code) or WhatsApp, talks to the assistant there, and receives alerts.
- **External profiles.** Championship and federation profile links live on the athlete page.

## Admin panel and mobile app (PWA)

- The Django admin at **`/admin/`** manages every part of the site (users, terms, tests, scores, plans, classes, shop, content, digital twin, alerts, chat logs). See [ADMIN-GUIDE.md](ADMIN-GUIDE.md).
- The site is a **PWA**: it installs on a phone from the browser ("Add to Home Screen"), has an app icon and an offline shell. Install works over HTTPS, so it is ready for the VPS domain.
