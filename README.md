# DataSense AI

**Your data. Your questions. AI-powered answers.**

DataSense AI is a Streamlit-based data analysis assistant. It accepts CSV and Excel files, profiles data quality, provides basic statistical insights, generates visualisations, and optionally translates natural-language questions into read-only DuckDB SQL using an LLM.

## Features

- CSV and Excel upload
- Dataset preview and KPI summary
- Missing-value, duplicate and column profiling
- Basic statistical insights
- Natural-language-to-SQL using OpenAI (optional)
- Read-only SQL validation before execution
- Interactive Plotly charts
- Download query results as CSV

## Tech stack

Python, Streamlit, Pandas, DuckDB, Plotly, OpenAI API.

## Run locally

1. Install Python 3.10 or newer.
2. Create and activate a virtual environment.
3. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

4. Optional: copy `.env.example` to `.env` and add your OpenAI API key.
5. Start the app:

   ```bash
   streamlit run app.py
   ```

Without an API key, upload, profiling, basic insights and chart exploration still work. Natural-language SQL requires an API key.

## Example questions

- Which product generated the highest revenue?
- Show total revenue by region.
- Which month had the highest sales?
- What are the top five products by quantity sold?

The questions depend on the column names and meaning in the uploaded dataset.

## Deployment

Deploy this repository using Streamlit Community Cloud:
1. Push the project to GitHub.
2. Sign in to Streamlit Community Cloud.
3. Create an app from the repository and select `app.py`.
4. Add `OPENAI_API_KEY` and `OPENAI_MODEL` under the app's Secrets settings if enabling AI.
5. Deploy and test with a non-sensitive sample dataset.

Never commit `.env` or API keys to GitHub.

## Important limitations

- This is a competition prototype, not a certified financial or business decision system.
- LLM-generated SQL can be wrong. The app applies a basic read-only SQL check, but this is not a complete security boundary.
- Do not upload confidential, regulated, or personally identifiable data.
- Validate every important result against a known calculation before presenting it.

## Next improvements

- Stronger SQL parsing and query limits
- Automated chart recommendations
- Data dictionary and column semantic inference
- Evaluation set with expected answers
- AI-generated written report with evidence linked to query results
- Better handling of dates, currency, large files and ambiguous questions
