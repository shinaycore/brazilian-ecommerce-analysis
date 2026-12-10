# Project decisions

## Dataset: Olist Brazilian E-Commerce, plus the Olist Marketing Funnel
- 9 linked tables, so the data can be modelled properly in MySQL and as a star schema in Power BI
- Full order timeline (purchase → approval → carrier → delivered, plus the estimated date), so lateness can be measured
- About 99k reviews with star scores, and geolocation data for maps
- The Marketing Funnel joins through `seller_id` and adds seller acquisition (B2B)
- Known limitation: only about 3% of customers buy again, so this becomes the central question, and the model predicts
  bad reviews or late deliveries instead of churn

Other options considered: UCI Online Retail II (one table only), Dunnhumby Complete Journey (dates stored as day numbers),
Maven Fuzzy Factory (a course dataset that many people use).

## Tool roles (each tool does a different job)
- MySQL: the base everything reads from
- Python notebooks: statistics and the predictive model
- Plotly Dash: interactive analysis app (animations, multiple pages, cross-filtering); chosen over Streamlit
- Power BI: executive KPI report
- Excel (optional): what-if impact model

## Deployment
- The Dash app runs on Render and reads Parquet files exported from the MySQL views
- Power BI is shared as the .pbix file, screenshots and a GIF ("Publish to web" needs a work account)
