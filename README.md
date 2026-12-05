# DataSense AI

**A local data analytics workspace built with Python and Streamlit.**

DataSense AI helps users explore CSV and Excel datasets, inspect data quality, ask supported questions in plain English, discover patterns, and export an analysis report as a PDF.

> **Project status:** Version 9 · Local prototype  
> **Analytics mode:** Local, rule-based Python/Pandas processing. No OpenAI API key or paid API credits are required.

## Features

- **CSV and Excel upload** — work with `.csv`, `.xlsx`, and `.xls` files.
- **Dataset overview** — inspect dataset dimensions and summary information.
- **Data quality profile** — review missing values, duplicate rows, and numeric summaries.
- **Ask your data** — ask supported natural-language questions answered using local Python/Pandas logic.
- **Explore data** — create interactive visualizations and inspect relationships in the dataset.
- **Advanced analytics** — examine numeric correlations, time-based trends, category rankings, and rule-based observations.
- **PDF analysis report** — export a report containing dataset summaries and available analytical visuals.

## Technology stack

| Area | Technology |
|---|---|
| User interface | Streamlit |
| Data processing | Python, Pandas, NumPy |
| Query / analytical support | DuckDB |
| Interactive charts | Plotly |
| Static report charts | Matplotlib |
| PDF generation | ReportLab |
| Excel support | OpenPyXL, xlrd |

## Project structure

```text
DataSense-AI/
├── app.py
├── requirements.txt
├── README.md
├── .gitignore
└── data/
    └── sample_retail_sales.csv
```

## Run locally (Windows PowerShell)

### 1. Clone the repository

```powershell
git clone https://github.com/vasundhara2509/DataSense-AI.git
cd DataSense-AI
```

### 2. Create and activate a virtual environment

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

If PowerShell does not allow activation, you can use the virtual-environment Python executable directly in the commands below.

### 3. Install dependencies

```powershell
python -m pip install -r requirements.txt
```

### 4. Start the app

```powershell
streamlit run app.py
```

Then open the local address shown in the terminal (usually `http://localhost:8501`).

Alternative without activating the environment:

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe -m streamlit run app.py
```

## How the application works

```mermaid
flowchart TD
    A[User uploads CSV or Excel] --> B[Streamlit interface]
    B --> C[Load data with Pandas]
    C --> D[Dataset overview and data quality]
    C --> E[Local question engine]
    C --> F[Exploration and charts]
    C --> G[Advanced analytics]
    D --> H[Analysis results]
    E --> H
    F --> H
    G --> H
    H --> I[PDF report export]
```

## Sample dataset

A small synthetic retail sales dataset is included in `data/sample_retail_sales.csv` so the app can be tried without preparing a dataset first.

The sample data is illustrative and does not represent real customer or business transactions.

## Important limitations

- The question-answering engine is **rule-based** and uses local Python/Pandas logic. It is not a connected large language model or generative-AI service.
- Supported questions depend on the available columns and implemented question patterns.
- Correlation and outlier detection identify statistical patterns; they do not establish causation.
- Check the dataset and validate results with domain knowledge before using findings for business decisions.
- The application is a local prototype. This repository does not provide a hosted deployment.

## Privacy and responsible use

- Use only data that you are authorized to process.
- Do not commit `.env` files, credentials, API keys, private datasets, or personally identifiable information.
- The included `.gitignore` excludes common local secrets and virtual-environment files. Review `git status` before every push.

## Future improvements

- Add more flexible natural-language question coverage.
- Add user-selectable report sections and report branding.
- Add automated tests for data loading, analytics, and PDF generation.
- Add optional deployment after privacy and security review.

## Author

**GitHub:** [@vasundhara2509](https://github.com/vasundhara2509)  
**Project repository:** [DataSense-AI](https://github.com/vasundhara2509/DataSense-AI)

## Application screenshots

### Overview
![DataSense AI overview](screenshots/overview.png)

### Data preview and automatic insights
![Data preview](screenshots/data-preview.png)

### Data quality
![Data quality profile](screenshots/data-quality.png)

### Explore and visualizations
![Explore charts](screenshots/explore.png)

### Advanced analytics
![Advanced analytics](screenshots/advanced-analytics.png)

### PDF analysis report
![PDF report preview](screenshots/pdf-report.png)
