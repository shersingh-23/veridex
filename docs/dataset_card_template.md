# Dataset card: [NAME]

- **What it is:** [N] hand-labeled (question, context, answer, criterion, verdict) items for calibrating LLM judges.
- **Language/slices:** English, Hinglish (romanised Hindi + English), typo-heavy. Counts per slice: [..].
- **Creation:** items were written by [you] for a fictional company; no real customer data; no employer data.
- **Labeling:** protocol in `docs/labeling_protocol.md`; labelers: [N], sessions: [..]; intra-rater kappa [..]; human-human kappa [..].
- **Class balance:** [..]% pass per criterion.
- **License:** CC BY 4.0 (text written by the author). Code is MIT.
- **Intended use:** measuring judge agreement; NOT for training models to imitate the labels.
- **Limitations:** single or few labelers, small n, synthetic company, snapshot in time.
- **Citation:** [..]
