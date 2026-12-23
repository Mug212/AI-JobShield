# Demo script and likely questions

## Three-minute demo

1. **0:00 The problem.** "Job scams ask freshers for a fee, then disappear and come back under a new company name. The phone number and payment ID often stay the same."
2. **0:30 Obvious scam.** Check a job, load *Obvious scam*. Point at the highlighted words and the reasons.
3. **1:00 The important one.** Load *Clean words, bad network*. The wording scores low. The network raises it, because `n0vatek-jobs.example` belongs to a known ring.
4. **1:40 Fraud network.** Select the domain, then follow it to the other postings.
5. **2:15 Resume match.** Upload your own resume with a job description.
6. **2:40 How well it works.** Show the mistakes list, and say the data is synthetic before anyone asks.

## Questions to prepare

**Why not just ask an LLM if it is a scam?** Its answer can change between runs and it can invent reasons. Rules point at exact characters, and the score can be reproduced and tested.

**Why noisy-OR?** Independent warning signs should add up, but never pass 100%. Two medium signs should count for more than one.

**How do you avoid false accusations?** Negation handling, a capped model weight, a network rule that needs at least two high-risk neighbours making up 40% of the matches, and wording that says "lead", not "fraud".

**How do you find look-alike domains?** `skeleton()` in `entities.py` reduces each domain to a common form, so `n0vatek-jobs` and `novatek-careers` match. Grouping is O(n), while comparing every pair is O(n²).

**What about privacy?** Users can only open their own scans. The network shows another person's post as "Posting from another user". Resume text is never saved. Deleting an account deletes its data.

**What breaks at a million postings?** `network.build()` loads the whole graph for each request. I would store cluster IDs, update them when a scan arrives, and move that work to a queue.

**What would you improve first?** Real labelled data, then Hindi and Hinglish.

## Make it yours

Read `rules.py`, `scoring.py` and `network.py` until you can explain every line. Then add one feature alone, such as a new rule with a test, or Hinglish patterns. Interviewers often ask for a live change.
