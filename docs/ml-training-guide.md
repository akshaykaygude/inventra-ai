# Training and experiment tracking

Install `.[dev,ml,ml-training,ml-explain]` in a Python 3.11 virtual environment. The API can start with the base dependencies. Inference requires `.[ml]` plus any library used by the selected model. Scikit-learn supplies preprocessing and core models. XGBoost and LightGBM supply optional tree candidates. Optuna controls seeded temporal search. MLflow Skinny records local experiments. Joblib stores trusted pipelines. SHAP supplies optional tree explanations.

Set `INVENTRA_DATABASE_URL` and configure absolute artifact directories with `INVENTRA_ML_CONFIG`. Use the same dataset root as the DEV-018 publication. Apply Alembic before training. For demonstration, use an isolated database and configure the DEV-018 analytical destination explicitly.

```powershell
python -m alembic upgrade head
python -m inventra_ai.data_engineering.cli build-datasets --source synthetic --profile fixture
python -m inventra_ai.data_engineering.cli build-datasets --source synthetic --profile fixture --days 230 --products 22 --customers 20
python -m inventra_ai.ml.cli validate --source SYNTHETIC
python -m inventra_ai.ml.cli baseline --source SYNTHETIC --family demand
python -m inventra_ai.ml.cli train --source SYNTHETIC
python -m inventra_ai.ml.cli tune --source SYNTHETIC --family expiry-risk
python -m inventra_ai.ml.cli evaluate --source SYNTHETIC
python -m inventra_ai.ml.cli compare --source SYNTHETIC --family demand
python -m inventra_ai.ml.cli models --source SYNTHETIC
python -m inventra_ai.ml.cli batch --source SYNTHETIC requests.json
python -m inventra_ai.ml.cli monitor --source SYNTHETIC <model-id>
```

Training uses one CPU thread by default, a bounded artifact row count and up to 10 trials per tunable candidate. The time budget stops scheduling work at candidate and fold boundaries. Estimators already fitting a fold can finish. CI uses the core ML dependencies and the disposable PostgreSQL service. The example CI configuration reduces fold and trial counts.

MLflow uses a local SQLite tracking store. Experiment names include source and family. Application training run IDs and DEV-018 versions are tags. Reports contain selection and final metrics, comparisons and trials. The application registry controls deployment. MLflow records do not grant serving eligibility.
