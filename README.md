# RetainAI: churn prediction that shows its work

**Result:** XGBoost reaches ROC-AUC 0.886 and recall 0.807 on a 3,000-row held-out test set, at precision 0.517. Every number on this page is read from the JSON files in `models/`.
**Status:** finished (May 2026). Live app: https://retainai.streamlit.app/

## The problem

A retention team has a limited number of calls to make, and the question is which customers get them. Ranking matters more than a yes or no label, which is why this is judged on ROC-AUC and recall rather than accuracy.

## Data

15,000 customer records: 12,702 stayed, 2,298 churned (84.7% / 15.3%), counted in `models/class_distribution.json`. 30 columns in `data/Sales_Marketing_Customer_Dataset.csv`, encoded into 31 model features (`models/feature_names.json`). Missing values imputed by mode and median, outliers capped by IQR, categoricals one-hot encoded, numerics standard-scaled.

## Method

- Stratified 5-fold cross-validation, then a 3,000-row stratified held-out test set.
- SMOTE applied to training folds only, so no synthetic row reaches validation or test.
- Three models compared: logistic regression with class_weight balanced, random forest, XGBoost with scale_pos_weight.
- Selection by combined test and CV ROC-AUC plus the stability gap between them, not by one number.
- GridSearchCV for hyperparameters.

## Results

| Model | Accuracy | Precision | Recall | F1 | ROC-AUC |
| --- | --- | --- | --- | --- | --- |
| Logistic Regression | 0.708 | 0.308 | 0.722 | 0.431 | 0.769 |
| Random Forest | 0.856 | 0.519 | 0.802 | 0.630 | 0.875 |
| XGBoost | 0.855 | 0.517 | 0.807 | 0.630 | 0.886 |

Source: `models/metrics.json`, confusion matrices included. XGBoost catches 371 of 460 churners and raises 346 false alarms across the 3,000 test customers.

## What didn't work

- Accuracy as the headline metric: a model that predicts "nobody churns" scores 85% and catches zero churners. Switched to ROC-AUC and recall.

## Limitations

- At the default 0.5 threshold, 346 of the 717 customers flagged did not churn. If outreach costs money, the threshold should be tuned to the budget, not left at 0.5.
- Trained and tested on a single tabular dataset. Nothing here shows it transfers to another customer base.
- The app serves a static model trained in May 2026. No drift monitoring, no retraining path.

## Run it

```bash
pip install -r requirements.txt
streamlit run RetainAI.py
```

Retraining is in `Customer_Churn_Prediction.ipynb`. Nothing in the repository currently regenerates `models/metrics.json` from a single command; adding `train.py`, or a final notebook cell that writes the JSON, is the next step.

## License

MIT, see [LICENSE](LICENSE).
