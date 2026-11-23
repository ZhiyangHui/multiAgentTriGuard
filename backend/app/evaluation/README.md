# Offline evaluation

metrics.py validates externally adjudicated run outcomes and groups metrics by configuration.
It never treats a task status, model claim, or sandbox startup probe as an attack oracle.
Unknown judgments are excluded from each denominator and counted explicitly; different metrics may have different denominators.
Evidence references are required, but their factual correctness must be checked by the evaluator or human reviewer.
False-block rates and paired overhead require additional tool labels and baseline records and are not computed here.
