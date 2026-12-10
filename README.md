# Olist E-Commerce Analytics

An end-to-end data analytics case study of the **Olist Brazilian E-Commerce** marketplace (about 100k orders, 2016–2018).

> **Central question:** 97% of customers never place a second order. What drives this, and what should the business fix first?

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
powerbi/       Power BI report (.pbix) and screenshots
excel/         Excel what-if model
reports/       findings, figures and recommendations memo
docs/          design notes
```

## Status

🚧 In progress. See the [project plan](docs/project-plan.md) for phases and progress.

## Data

[Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) and
[Marketing Funnel by Olist](https://www.kaggle.com/datasets/olistbr/marketing-funnel-olist), licensed CC BY-NC-SA 4.0.
