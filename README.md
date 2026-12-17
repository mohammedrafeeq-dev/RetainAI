# RetainAI: churn prediction that shows its work

**Result:** the saved evaluation in `models/metrics.json` records XGBoost at ROC-AUC 0.886, recall 0.807 and precision 0.517 on a 3,000-row held-out test set, catching 371 of the 460 churners. These are archived figures from one run saved in the repository, not a fresh retrain: the app reads them straight from the JSON files in `models/` and nothing in this repository re-ran them to produce this page.
**Status:** finished (May 2026). Live app: https://retainai.streamlit.app/

## The problem

A retention team has a limited number of calls to make, and the question is which customers get them. Ranking matters more than a yes or no label, which is why this is judged on ROC-AUC and recall rather than accuracy.

## Data

15,000 customer records: 12,702 stayed, 2,298 churned (84.7% / 15.3%), counted in `models/class_distribution.json`. 30 columns in `data/Sales_Marketing_Customer_Dataset.csv`, encoded into 31 model features (`models/feature_names.json`). Missing values imputed by mode and median, outliers capped by IQR, categoricals one-hot encoded, numerics standard-scaled.

## Method

- Stratified 5-fold cross-validation, then a 3,000-row stratified held-out test set.
- SMOTE applied to the training rows only, so no synthetic row reaches the test set.
- The archived run fitted its encoder and scaler on the whole dataset before the split, and its cross-validation loop was not resampled. `train.py` repeats the run with every preprocessing step and SMOTE fitted inside the training fold; those figures are kept in `models/metrics_corrected_rerun.json` and listed separately below.
- Three models compared: logistic regression with class_weight balanced, random forest, XGBoost with scale_pos_weight.
- Selection by combined test and CV ROC-AUC plus the stability gap between them, not by one number.
- GridSearchCV for hyperparameters.

## Results — archived evaluation

From `models/metrics.json`, the run saved in the repository (May 2026).

| Model | Accuracy | Precision | Recall | F1 | ROC-AUC |
| --- | --- | --- | --- | --- | --- |
| Logistic Regression | 0.708 | 0.308 | 0.722 | 0.431 | 0.769 |
| Random Forest | 0.856 | 0.519 | 0.802 | 0.630 | 0.875 |
| XGBoost | 0.855 | 0.517 | 0.807 | 0.630 | 0.886 |

Source: `models/metrics.json`, confusion matrices included. XGBoost catches 371 of 460 churners and raises 346 false alarms across the 3,000 test customers. Those counts are the same run as the table above, not a second experiment.

## Corrected rerun (leakage fixed)

`python train.py` reruns the same cleaning, split, models and hyper-parameters with the IQR caps, one-hot encoder, scaler and SMOTE fitted inside the training fold only, and a 5-fold cross-validation that refits all of them per fold. It writes `models/metrics_corrected_rerun.json` and never touches `models/metrics.json`, so the two sets are never mixed. Produced 17 December 2026 on 15,000 rows (12,000 train / 3,000 test, stratified, random_state 42).

| Model | Accuracy | Precision | Recall | F1 | ROC-AUC | CV ROC-AUC |
| --- | --- | --- | --- | --- | --- | --- |
| Logistic Regression | 0.707 | 0.307 | 0.722 | 0.431 | 0.769 | 0.771 |
| Random Forest | 0.857 | 0.521 | 0.807 | 0.633 | 0.875 | 0.865 |
| XGBoost | 0.855 | 0.517 | 0.813 | 0.632 | 0.887 | 0.877 |

In this corrected rerun XGBoost catches 374 of 460 churners and raises 349 false alarms. The two runs land within about a tenth of a point of each other on every metric (ROC-AUC 0.886 archived against 0.887 corrected), so the leakage did not flatter the archived numbers; the ranking and the recall barely move. They are still two different runs, and the figures above and the figures in `models/metrics.json` are never quoted together.

## What didn't work

- Accuracy as the headline metric: a model that predicts "nobody churns" scores 85% and catches zero churners. Switched to ROC-AUC and recall.

## Limitations

- At the default 0.5 threshold, 346 of the 717 customers flagged did not churn. If outreach costs money, the threshold should be tuned to the budget, not left at 0.5.
- Trained and tested on a single tabular dataset. Nothing here shows it transfers to another customer base.
- The app serves a static model trained in May 2026. No drift monitoring, and `train.py` produces a corrected evaluation but does not write new model files.

## Run it

```bash
pip install -r requirements.txt
streamlit run RetainAI.py
```

Retraining is in `Customer_Churn_Prediction.ipynb`, whose saved outputs are the archived run the app displays. `python train.py` regenerates a fold-clean evaluation into `models/metrics_corrected_rerun.json` in about a minute; it does not overwrite `models/metrics.json`, and nothing in the repository yet retrains the pickled models the app serves.

## License

MIT, see [LICENSE](LICENSE).
