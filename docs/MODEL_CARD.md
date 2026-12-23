# Model card

**Task:** estimate whether the wording of a job post resembles a scam.
**Method:** TF-IDF on words and word pairs, then logistic regression without an intercept.
**Role:** one of three inputs. By itself it can never push a post to "high risk".

## Data

Training posts are composed from invented sentences. Scam posts often include professional sentences, as real ones do. The test set uses different sentences. A further 24 hard cases were written by hand.

One disclosure: the training sentences were widened after an early version did badly on the test set. No test sentence was copied, but the test set is therefore not fully blind.

## Results on synthetic data

| Set | System | Precision | Recall | F1 |
| --- | --- | --- | --- | --- |
| Test, 400 posts | Rules only | 100% | 83.5% | 91.0% |
| | Model only | 92.5% | 98.0% | 95.1% |
| | Combined | 100% | 88.5% | 93.9% |
| Hard cases, 24 posts | Rules only | 90.9% | 83.3% | 87.0% |
| | Model only | 57.1% | 100% | 72.7% |
| | Combined | 90.9% | 83.3% | 87.0% |

What this says, plainly:

- **The model alone is too suspicious on unfamiliar text.** It wrongly marked 9 of 12 honest hard cases. That is why its weight is capped.
- **The combined system trades recall for fewer false alarms.** Calling an honest employer a scam does real harm.
- **On the hard cases the model adds nothing beyond the rules.** Real training data is the most valuable next step.

Known mistakes: it misses scams that rely on a penalty contract, and it can flag a fraud-analyst job because the post talks about "registration fee scams".

## Before real use

1. Train on a real, licensed dataset with `python -m app.scoring --csv file.csv`.
2. Measure on posts that were labelled independently and are newer than the training data.
3. Report the results at the real scam rate, which is far below 50%.
4. Check Hindi, Urdu and Hinglish posts. They are not covered today.
