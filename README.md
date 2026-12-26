# Zippto Night Owl
## Night-Time Business Performance & Free-Delivery Experiment Analysis

**Competition:** India AI Open - Round 2  
**Track:** Data Analyst (Gen AI)  
**Project:** Zippto Night Owl

## 1. Project Overview

Zippto Night Owl is a data analytics project focused on evaluating the business performance of a food delivery platform's night-time operations and measuring the impact of a free-delivery experiment.

The analysis examines order demand, customer behaviour, delivery performance, contribution margins, refunds, and experiment effectiveness.

## 2. Business Objectives

- Measure night-time order share and customer behaviour.
- Compare day and night average order value.
- Evaluate on-time delivery performance.
- Calculate contribution margin by city, hour, and day type.
- Compare day and night refund rates.
- Evaluate the free-delivery experiment.
- Examine whether the experiment effect changes over time.
- Provide actionable business recommendations.

## 3. Technology Stack

- Python
- Pandas
- NumPy
- SciPy
- Statsmodels
- Streamlit
- Plotly
- Git and GitHub

## 4. Data Processing

The data-cleaning workflow includes:

- Exact duplicate removal.
- Repeated order-ID handling.
- Test-order exclusion.
- Timestamp standardization to IST.
- City-name standardization.
- Delivered, cancelled, and refund-order separation.
- Refund linkage to original orders.
- Data-quality validation.

No business orders were deleted merely because they had negative cost values.

## 5. Key Business Findings

| Metric | Result |
|---|---:|
| Delivered orders since launch | 173,726 |
| Night orders | 29,343 |
| Night order share | 16.89% |
| Day average order value | ₹575.30 |
| Night average order value | ₹475.08 |
| Day on-time delivery | 66.58% |
| Night on-time delivery | 80.31% |
| Day contribution per order | ₹97.17 |
| Night contribution per order | -₹22.78 |
| Day refund rate | 1.81% |
| Night refund rate | 2.72% |

## 6. Free-Delivery Experiment

The experiment compared customers assigned to a control group with customers assigned to a free-delivery group.

Key results:

- Control night orders per assigned user: 0.6501
- Free-delivery night orders per assigned user: 0.7467
- Unadjusted lift: 14.85%
- Adjusted lift during weeks 1-4: 22.20%
- Adjusted lift during weeks 5-8: 7.46%

The adjusted analysis uses a Poisson Generalized Estimating Equation (GEE), customer-level clustering, and city and signup-tenure adjustments.

The treatment effect weakened over the experiment. This is consistent with a fading effect, but does not establish novelty as its cause.

Importantly, higher night-order volume did not translate into higher average contribution margin per assigned user.

## 7. Dashboard

The Streamlit dashboard provides:

- Business overview KPIs.
- City-wise performance.
- Day versus night comparisons.
- On-time delivery analysis.
- Contribution margin analysis.
- Refund analysis.
- Free-delivery experiment results.
- Data-quality summary.

Dashboard filters include city and date selection. Some experiment and precomputed financial outputs use full-period estimates and are not recalculated by those filters.

## 8. Repository Structure

```text
Zippto_Night_Owl/
│
├── analysis.py
├── data_cleaning.py
├── create_clean_dataset.py
├── create_public_dataset.py
├── experiment_deep_dive.py
├── experiment_adjusted_analysis.py
├── dashboard.py
│
├── questions.md
├── cfo_memo.md
├── README.md
├── requirements.txt
├── .gitignore
│
└── outputs/
    ├── cleaning_summary.json
    ├── analysis_answers.json
    ├── contribution_margin_day_night.csv
    ├── contribution_margin_by_city.csv
    ├── contribution_margin_by_hour.csv
    ├── refund_rate_by_day_type.csv
    ├── experiment_summary.csv
    └── adjusted experiment results and supporting analysis
```

## 9. Running the Project

Install dependencies:

```bash
pip install -r requirements.txt
```

Run the dashboard after placing the required permitted input and generated output files in their expected locations:

```bash
streamlit run dashboard.py
```

The competition's original datasets and row-level derived datasets are not included in this repository.

## 10. Data Privacy and Sharing

Raw competition datasets, customer/order-level records, and sensitive intermediate files are excluded from version control.

Aggregated results and derived outputs should only be shared publicly where permitted by the competition's data-sharing rules.

## 11. Business Recommendation

Night-time operations currently generate negative contribution margin per order despite stronger on-time delivery performance.

The free-delivery experiment increased night-order volume, but the adjusted effect weakened over time and average contribution margin per assigned user was lower in the treatment group.

Therefore, unrestricted free delivery should not be scaled without further profitability testing. Future experiments should evaluate targeted incentives, city-level economics, and fully loaded contribution costs.

---

**Project:** Zippto Night Owl  
**Focus:** Data Analytics | Unit Economics | Experiment Analysis | Business Intelligence
