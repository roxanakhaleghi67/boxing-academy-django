# Khaleghi Boxing Academy

[![Django](https://img.shields.io/badge/Django-6.x-0C4B33?logo=django&logoColor=white)](https://www.djangoproject.com/)
[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](#license)

A Persian (RTL) **web application for a boxing club and academy**. It runs the whole athlete
journey in one place: a structured curriculum, test tracking, **coach-approved AI training and
nutrition plans**, scientific benchmarks against international references, a **3D digital twin**
of every athlete, and a **zero-cost AI assistant** (a local LLM plus a local RAG index).
Everything is built to run on your own server, with no paid third-party service.

> **Live demo:** <https://server-c3b0394d-0deb-40ad-8a1f-7e2d8bf21e7c.ir-thr-fr1.arvancompute.ir/>
> **Persian docs:** [README.fa.md](README.fa.md) · **Technical setup:** [DEPLOY.md](DEPLOY.md)

![Home page](screenshots/home-hero.png)

## Features

- **Academy and terms.** Five general terms plus five specialised terms. In the specialised terms an
  athlete picks the **general** (no competition) or **championship** branch. Every term has its own
  tests and scoring.
- **Per-athlete account.** Profile, current term, coach, every test result and a progress view.
- **Strengths and weaknesses.** Each test as a percentage of the international standard, with a clear
  state (needs attention / improving / near international / championship).
- **Coach-approved AI plans.** A draft is built from the test results, the coach edits and
  **approves** it, and only then does the athlete see it.
- **Compare and the road to the Olympics.** General and boxing-specific readiness factors, Olympic
  references, the gap on each element and an **estimated time to close it**.
- **Timetable and online registration.** Each session has a coach, a level and live capacity.
- **Online shop.** Categories, search, cart and a demo checkout.
- **Content.** Scientific and analytical articles, an auto-updated **boxing news** feed, reference
  **documents** and a feedback section.
- **3D digital twin.** A live model of each athlete with what-if scenarios and critical-state alerts.
- **AI assistant.** A floating chat, plus Telegram and WhatsApp channels.
- **Evidence and transparency.** A record table built only from sourced studies (with source and date),
  and a public sources page. Automatic SEO, `robots.txt`, `sitemap.xml` and JSON-LD.
- **Technique library and on-phone comparison.** A library of boxing techniques with a video comparison
  that runs on the athlete's own phone (MediaPipe), plus a coach-knowledge-aware assistant.
- **Trends and progress.** Progress charts over time for each metric.
- **Roles, notifications and comments.** Admin, head coach, coach and manager roles, with comments,
  mentions and notifications.
- **System intro.** A public page that introduces the whole system for federations and visitors.
- **Android app and PWA.** A native WebView app with a Bluetooth heart-rate bridge and an **in-app
  update button**, plus an installable PWA for the browser.

## Screenshots

| Technique library | Scientific comparison |
|---|---|
| ![Technique library](screenshots/techniques.png) | ![Compare](screenshots/compare.png) |

| Academy and terms | Online shop |
|---|---|
| ![Academy](screenshots/academy.png) | ![Shop](screenshots/shop.png) |

| Android app | System overview |
|---|---|
| ![Android app](screenshots/app.png) | ![System overview](screenshots/system.png) |

## Architecture

```mermaid
flowchart TB
  subgraph Client
    PWA["PWA / browser (RTL)"]
    APK["Android app (WebView + BLE heart rate)"]
  end
  subgraph Django["Django (Python) — server side"]
    accounts["accounts — users, roles, profiles"]
    academy["academy — terms, tests, benchmarks, OCR"]
    training["training — coach-approved plans"]
    schedule["schedule — classes and enrolment"]
    shop["shop — store, cart, orders"]
    content["content — news, articles, documents"]
    twin["twin — digital twin and device data"]
    chat["chat — assistant (LLM + RAG)"]
  end
  DB[("SQLite (dev) / PostgreSQL")]
  Ollama["Local LLM (Ollama)"]
  RAG[("RAG index — built from site content")]
  Anny["Anny research body mesh (CPU)"]
  Tesseract["Tesseract 5 OCR"]
  Feeds["Trusted boxing feeds"]
  PMC["Europe PMC (open access)"]

  PWA --> Django
  APK --> Django
  Django --> DB
  chat --> RAG
  chat --> Ollama
  twin --> Anny
  academy --> Tesseract
  content --> Feeds
  academy --> PMC
```

The app is a set of small Django apps (see [Project structure](#project-structure)) with server-rendered
RTL templates. No JavaScript framework and no external vector service: the RAG index and the LLM both
run locally, which keeps the running cost at zero.

## The digital twin (technical)

Each athlete gets a live model driven by their own test results and any connected phone or watch.

- **Research-grade body shape.** The mesh comes from **Anny** (NAVER Labs, Apache-2.0). A short-lived
  CPU worker solves the shape parameters so the model matches the athlete's **height and weight**,
  takes the muscle build from **FFMI**, the age and sex from the profile, and nudges the local waist
  circumference when it is provided. The worker runs in its own process and frees memory afterwards.
- **Cache and artefacts.** The output is a **GLB** mesh plus a JSON skeleton with 104 joints, cached by
  a hash of the input measurements; the joint layer carries the injury markers. If the research mesh
  is unavailable, the front end falls back to a simpler built-in figure.
- **What-if engine.** It computes the acute-to-chronic workload ratio (ACWR), **injury risk**,
  safe weight-cut limits (about 1% of body mass per week), a prediction-confidence value based on how
  much real data exists, a **day-by-day timeline** (7 to 42 days) and practical Persian suggestions.
- **Two views.** A blue hologram view and a realistic view; the athlete's optional face photo is
  wrapped onto the head and the skin and hair colours are sampled from it.
- **Privacy.** The mesh and joint endpoints are only available to the profile owner. If an athlete
  sends no data, the twin estimates from the recorded tests and says so (it is not a medical device).

## Data pipeline

```mermaid
flowchart LR
  A["Trusted news and article feeds"] --> B["Boxing-only filter"]
  B --> C["Persian summary + free translation"]
  C --> D["Quality checks (Persian text, numbers kept)"]
  D --> RAG[("RAG index")]
  E["Europe PMC studies"] --> F["Median benchmark with source and date"]
  F --> RAG
  G["Watch / Health Connect / Bluetooth"] --> H["/twin/ingest/ (per-athlete token)"]
  H --> I["TwinSnapshot"]
  I --> J["Readiness, fatigue and recovery"]
  K["Photo of a test sheet"] --> L["Tesseract OCR"] --> M["Coach reviews and saves scores"]
```

- **Content:** trusted sources are filtered to boxing, summarised in Persian, translated with a free
  service, and only stored when quality checks pass. The original text is always kept beside the summary.
- **Records:** sensitivity is low and accuracy matters, so a number is stored only when it is found with
  the right unit next to a keyword, at least two studies qualify, and the median is taken. Every row
  keeps its source and last-sync date.
- **Images:** the publisher's `og:image` first, then a free Wikimedia Commons image with credit, and
  otherwise a designed SVG cover. Image cost is zero.
- **Device data:** each athlete has a personal ingest URL and token. A watch app, Health Connect or the
  in-page Web Bluetooth heart-rate reader posts to `/twin/ingest/`; each call creates a snapshot with a
  real source and recomputes readiness.
- **OCR:** a coach photographs a handwritten test sheet; Tesseract reads it, the coach corrects the
  rows and saves them as tests.

## Tech stack

| Layer | Technology |
|---|---|
| Backend | Django 6 (Python 3.12+) |
| Database | SQLite in development, switchable to PostgreSQL |
| Frontend | Django templates, HTML/CSS/JS, RTL Persian |
| AI assistant | Local LLM via Ollama, or any OpenAI-compatible free tier |
| Retrieval | Local, key-free RAG index over the site's own content |
| Digital twin | Anny body mesh (CPU), Three.js front end, Web Bluetooth |
| OCR | Tesseract 5 (Persian + English) |
| Mobile | Installable PWA + native Android WebView app with a BLE bridge |
| Deployment | Gunicorn + Nginx on a VPS, or Docker |

## Quick start (local)

```bash
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo      # sample data
python manage.py runserver
```

Open `http://127.0.0.1:8000/`. Full deployment notes (VPS, Docker, AI, twin): [DEPLOY.md](DEPLOY.md).

### Demo accounts

| Role | Username | Password |
|---|---|---|
| Athlete | `boxer` | `demo12345` |
| Coach | `coach` | `demo12345` |
| Manager (admin panel) | `manager` | `demo12345` |

Admin panel: `/admin/`. These are sample credentials created by `seed_demo`; change them before any
real use. See [ADMIN-GUIDE.md](ADMIN-GUIDE.md).

## AI assistant at zero cost

- **The RAG index is fully local and free.** It is built over the site's own articles, documents, news,
  terms, tests and records. No vector service and no API key.
- **The LLM has two interchangeable options:** a local **Ollama** model (zero cost), or any
  OpenAI-compatible endpoint on a **free tier** (Groq, OpenRouter, Google Gemini) set through
  environment variables.
- If the model is slow or offline, the answer falls back to the extractive RAG passage, so the chat
  never breaks. Keys stay on the server and never reach the browser.
- Olympic and international figures in the demo are **sample data** and should be replaced with
  verified, up-to-date official sources.

## Android app and PWA

- The site installs as a **PWA** ("Add to Home Screen") with an icon and an offline shell.
- A native **Android** app wraps the site in a WebView and adds a **Bluetooth heart-rate bridge** that
  posts live heart rate to the athlete's ingest URL. Build notes: [android/README.md](android/README.md).

## Project structure

```
boxing-academy/
  config/            Django settings, URLs and SEO helpers
  accounts/          Custom user, roles (athlete/coach/manager/admin) and athlete profile
  academy/           Terms, tests, scores, benchmarks, OCR and record syncing
  training/          Training and nutrition plans + the AI plan service
  schedule/          Class timetable and enrolment
  shop/              Store, cart and orders
  content/           Articles, news, documents, images and feedback
  chat/              Assistant (LLM + RAG engine)
  twin/              Digital twin: shape mesh, device ingest and what-if engine
  android/           Native Android (WebView + BLE) project
  templates/         RTL templates
  static/            CSS and JS
  screenshots/       README screenshots
```

## License

Released under the **MIT License** — see [LICENSE](LICENSE).

## Author

**Roxana Khaleghi** — [github.com/roxanakhaleghi67](https://github.com/roxanakhaleghi67)
