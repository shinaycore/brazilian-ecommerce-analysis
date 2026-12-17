# Olist E-Commerce Analytics

[![tests](https://github.com/shinaycore/brazilian-ecommerce-analysis/actions/workflows/tests.yml/badge.svg)](https://github.com/shinaycore/brazilian-ecommerce-analysis/actions/workflows/tests.yml)

An end-to-end data analytics case study of the **Olist Brazilian E-Commerce** marketplace (about 100k orders, 2016–2018).

> **Central question:** 97% of customers never place a second order. What drives this, and what should the business fix first?

**Live dashboard: [olist-dashboard-3fx4.onrender.com](https://olist-dashboard-3fx4.onrender.com/)**. It runs on Render's
free plan, which sleeps after 15 minutes without visitors, so the first visit after that can take about a minute.

## Tech stack

| Layer | Tools | Role |
|---|---|---|
| Database | MySQL 8 | Schema design, cleaning, analysis views (CTEs, window functions) |
| Analysis | Python (pandas, SciPy, statsmodels, scikit-learn, SHAP) | EDA, hypothesis tests, bad-review / late-delivery model |
| Web dashboard | Plotly Dash | Interactive, animated multi-page analysis app |
| BI report | Power BI | Executive KPI report (star schema, DAX) |
| What-if model | Excel | Scenario model for business impact |

## Project structure

```
data/          raw (Kaggle CSVs, not committed) and processed exports
sql/           MySQL schema, load scripts and analysis views
notebooks/     Python analysis notebooks
src/           reusable Python code (DB connection, data prep)
dashboard/     Plotly Dash web app
tests/         pytest suite for the dashboard (run by GitHub Actions on every push)
powerbi/       Power BI report (.pbix) and screenshots
excel/         Excel what-if model
reports/       findings, figures and recommendations memo
docs/          design notes
```

## Dashboard: tests and quality

**Tests:** `pytest` runs 295 tests in about 15 seconds, with no database needed (the dashboard reads the Parquet files
in `data/processed/`). They call every callback the way the browser does:
- on page load;
- under five filter cases, from all data down to no matching orders;
- at both ends of every slider, and with every toggle option;
- in light and dark mode.

They also check the interactions (shared links, clicks, CSV downloads) and that the statistics match the notebooks.
GitHub Actions runs them on every push.

```
python -m pip install -r requirements.txt
pytest
```

**Lighthouse** (13.9, run locally on a production-mode server, 18 Dec 2026). Mobile is Lighthouse's default simulated
mid-range phone on slow 4G; its performance score varies from run to run, so it is the median of 3 runs.

| Page | Performance, mobile | Performance, desktop | Accessibility | Best practices | SEO |
|---|---|---|---|---|---|
| Executive summary | 47 | 88–94 | 100 | 100 | 100 |
| Methodology | 46 | 69–82 | 100 | 100 | 100 |
| Customers | 37 | 33 | 95 | 100 | 100 |
| Geography | 37 | 18–44 | 95 | 100 | 100 |
| Delivery & satisfaction | 32 | 35–40 | 100 | 100 | 100 |
| Overview | 16 | 40–44 | 100 | 100 | 100 |
| Sellers & funnel | 16 | 34–39 | 100 | 100 | 100 |
| Model & what-if | 11 | 31–38 | 100 | 100 | 100 |

- **Accessibility** is checked in both themes. The two 95s come from the table library's (AG Grid) own header markup.
- **Performance:** the chart pages need Plotly's full charting library (about 1 MB compressed). Plotly's smaller builds
  leave out the treemap or the maps, which these pages use. On a desktop connection every page shows its first content
  in about 0.5 s.
- On the live site (Render), the scores are the same: summary page 48 mobile and 87 desktop, Overview 21 and 46,
  Geography 33 desktop, with 100 for accessibility, best practices and SEO.
- Details and the fixes Lighthouse led to are in [docs/decisions.md](docs/decisions.md#tests-and-quality-phase-45).

## Status

🚧 In progress. See the [project plan](docs/project-plan.md) for phases and progress.

## Data

[Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) and
[Marketing Funnel by Olist](https://www.kaggle.com/datasets/olistbr/marketing-funnel-olist), licensed CC BY-NC-SA 4.0.
