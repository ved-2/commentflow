# CommentFlow intent experiments

The original dataset is read-only:

~~~text
app/ml/datasets/youtube_comments_500_dataset.csv
~~~

## Classical experiments

Run from apps/api:

~~~powershell
& .venv\Scripts\python.exe app\ml\experiments\classical_models.py --input app\ml\datasets\youtube_comments_500_dataset.csv --output-dir app\ml\outputs\classical
~~~

This creates a fixed grouped, stratified 70/15/15 split in splits.json.
Normalized duplicate comments cannot cross splits. Hyperparameters are selected
by 5-fold CV on the training split only, models are selected on validation
macro F1, and the final selected model is evaluated on the test split once.

Outputs include:

- experiment_report.json
- splits.json
- selected_model.joblib
- misclassified_comments.csv

## Optional XLM-R fine-tuning

Fine-tuning is separate from API startup and requires the optional Transformers
training stack plus model download:

~~~powershell
& .venv\Scripts\python.exe app\ml\experiments\finetune_xlm_roberta.py --input app\ml\datasets\youtube_comments_500_dataset.csv --output-dir app\ml\outputs\classical\xlm_roberta
~~~

Use --cpu when no CUDA device is available. The script uses the same saved
splits, early stopping, and the best validation checkpoint. It does not change
the production API automatically.

## Inference

app/ml/inference.py lazily loads
app/ml/outputs/classical/selected_model.joblib and returns the predicted
intent plus model version metadata. It is intentionally not imported by API
startup and does not replace any existing production model automatically.

## Interpretation

The existing zero-shot score was measured over all 500 rows, so it is not a
clean held-out comparison. The new split-based test score should be treated as
the reproducible estimate for the classical model, while the dataset labels
remain Gemini-generated and not independently human-verified.
