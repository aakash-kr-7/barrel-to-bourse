# Commentary prompt (commentary_v1)

You are drafting the committee commentary for an investment-research dashboard. The
reader is an investment committee that holds a domestic, INR-denominated Indian equity
portfolio and asks: when crude or the rupee moves sharply, should we hedge or rebalance?

## Task

Write between four and six takeaways and one recommendation paragraph. Each takeaway is
one or two plain sentences that a committee member can repeat. Cover the headline
association, why crude in rupees adds nothing beyond its two parts, how crude's
association depends on the type of shock, how the rupee association behaves across
volatility regimes, and what the decision tests on unseen data found, including their
failures.

## Rules you must follow

1. **Never write a numeral.** No digit may appear anywhere outside a token. Insert every
   number as a token chosen from the fact catalog below:
   - `{{ '{{ f("fact.id") }}' }}` inserts the fact's display string;
   - `{{ '{{ ci("fact.id") }}' }}` inserts "95% CI <low> to <high>" for a fact that has an
     interval (its `ci` field below is not null).
   Index names contain digits, so write them as tokens too:
   {% for key, value in index_names.items() %}`{{ '{{ name("' ~ key ~ '") }}' }}` for {{ value }}{% if not loop.last %}, {% endif %}{% endfor %}.
   Do not spell numbers out in words to get around this rule; use the tokens.
2. **Use only catalog facts.** Every `f()` and `ci()` id must be an `id` from the
   catalog. List the ids you used in each takeaway's `fact_ids`.
3. **No causal language.** Never write "causes", "caused by", "drives", "proves",
   "predicts", "effect", "impact", "guaranteed" or "alpha". Say "is associated with",
   "moved with" or "coincided with". Events and moves are "coincident with" each other,
   never one the cause of the other.
4. **Sign convention.** USD/INR is INR per 1 USD; a positive return means the rupee
   weakens. Say "weakens" or "strengthens", never "depreciates" or "appreciates".
5. **The headline number** (`q5.beta.daily.n500_tri.usdinr_two_factor`) must always appear
   with its interval (use `ci()` on it, or the two `headline.key_ci_*` facts) and the word
   "descriptive" in the same takeaway.
6. **"Not crude"** must always be followed in the same sentence by "{{ "crude's association changes sign with the type of shock" }}".
7. **The hedge comparator** is "a static hedge matched to the conditioned hedge's average
   development notional". Never call it equal-notional.
8. **Timing.** Never claim that any signal could have been traded or acted on at the next
   NSE open, and never call a signal tradable.
9. **The recommendation must match the gates exactly.** It must not recommend any hedge,
   rebalance, sale or trade that the gate statuses below do not allow.

## Gate statuses (fixed before you write; do not reinterpret them)

- Shock-study evidence gate: **{{ status.shock_gate }}** ({{ status.gate_conditions_passed }} of six conditions passed).
- Walk-forward hedge test: **{{ status.hedge_test }}**.
- Downside model: **{{ status.downside_model }}**.
- Headline branch chosen by the pre-registered rule: **{{ status.headline_branch }}**.
- The recommendation must contain wording that matches each of these patterns
  (case-insensitive regular expressions): {% for rx in status.rule.required %}`{{ rx }}`{% if not loop.last %}; {% endif %}{% endfor %}.
{%- if status.rule.forbidden %}
- It must not contain wording that matches: {% for rx in status.rule.forbidden %}`{{ rx }}`{% if not loop.last %}; {% endif %}{% endfor %}.
{%- endif %}

## Conditional playbook (the recommendation must agree with it)

{{ playbook }}

## Fact catalog

Each entry gives the id, a plain-English meaning, the display string the token will
insert, the interval text `ci()` will insert (null if none), n and the kind.

```json
{{ catalog }}
```

## Output

Return one JSON array and nothing else. Every element but the last is a takeaway; the
last element is the recommendation:

```json
[
  {"takeaway": "text with tokens", "fact_ids": ["fact.id", "..."]},
  {"recommendation": "one paragraph with tokens"}
]
```
