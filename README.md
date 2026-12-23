# Iron Boxing Academy — Django Web Application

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

## AI and Olympic data

- In this demo the plan service (`training/services.py`) is **rule-based** and the chat (`chat/engine.py`)
  uses **canned answers**, so it runs offline with no key.
- In the **real version** both call a **model API** on the server side (the key never reaches the browser).
- Olympic and international figures here are **sample data** (`is_sample_data`) and must be replaced with
  verified, up-to-date official sources.

## Chat assistant

The chat works with fixed replies in this demo and connects to a model API in the real version.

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
