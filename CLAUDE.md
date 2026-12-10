# CLAUDE.md

## What this project is
A portfolio project to strengthen my **data analyst / data scientist** profile. My resume already shows ML engineering
and GenAI work; this project must show **SQL (MySQL), statistics, Python analysis, a Python web dashboard (Plotly Dash),
Power BI and Excel**, all ending in business recommendations backed by numbers.

Dataset: Olist Brazilian E-Commerce plus the Olist Marketing Funnel (Kaggle). The CSVs live in `data/raw/` and are never committed.

## The plan
**`docs/project-plan.md` is the source of truth.** Work through it phase by phase:
1. Read the plan and find the first unticked item.
2. Do that item, then tick its box in the plan and add a line to the **Progress log** at the bottom.
3. Commit after each completed item, with a clear message. Push when I ask, or at the end of a session.

Design decisions and the reasons for them are in `docs/decisions.md`. If we change a decision, update that file.

## How to work with me
- I need to be able to **explain every part in an interview**. Explain briefly what you're doing and why, especially SQL
  techniques, statistical tests and modelling choices. Don't produce big blocks of code without explaining them.
- Ask before changing the dataset, the stack or the scope of the plan.
- Prefer clear, readable code over clever code. Use comments only where the reason isn't obvious.

## Environment
- Windows PC; MySQL 8 runs locally. The login details are in `.env` (see `.env.example`), loaded with `python-dotenv`.
- Python virtual environment in `.venv`; the dependencies are in `requirements.txt`. Add new packages there.
- Run commands from the repo root.

## Conventions
- All analysis reads from MySQL through `src/db.py`, not straight from the CSVs.
- SQL files are numbered (`sql/01_schema.sql`, `sql/02_...`) and can be re-run safely.
- Count people with `customer_unique_id`; `customer_id` is one per order.
- Trend analysis uses 2017-01-01 to 2018-08-31 (the data outside that range is sparse).
- Models: no leakage (no review text or dates as features), time-based train/test split.
- Dashboard data: Parquet files in `data/processed/`, produced by `src/export_views.py`.
- Never commit `.env`, raw CSVs or large files.
