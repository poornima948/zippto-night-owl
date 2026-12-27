# Zippto Night Owl: are late-night orders making or losing money?

**Answer:** losing. Night orders make Rs -21.52 each (day: Rs +97.17). Free night delivery's lift fades to zero by week 8.

- Report with CFO memo: [report/Zippto_Night_Owl_Report.pdf](report/Zippto_Night_Owl_Report.pdf)
- Notebook with code and outputs: [zippto_night_owl.ipynb](zippto_night_owl.ipynb)
- Cleaning (pandas): [src/clean.py](src/clean.py)
- Margin and the 12 questions (SQL, DuckDB): [sql/](sql/)
- Bonus (day-order effect, 4-week night forecast): section 6 of the report; code in [src/analysis.py](src/analysis.py)
- Dashboard: `streamlit run app.py`

## Reproduce
1. Download the challenge dataset and put the files in `data/`.
2. `pip install -r requirements.txt -r requirements-analysis.txt`
3. `python src/build.py`      # clean, build margin table, print the 12 answers
4. `python src/experiment.py`  # A/B readout
5. `python src/analysis.py`    # data quality, margin tables, scenarios, bonus
6. `python src/verify.py`      # independent pandas check of the 12 answers



