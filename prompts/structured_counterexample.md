The candidate you proposed failed verification.

Failure category: **{category}** — {category_description}

Configuration: `{config}`

Violated property: `{property_name}`

```tla
{property_definition}
```

Counterexample as a normalized sequence of transitions (only variables that
changed are shown; `m` is the message handled by the step):

{structured_trace}

Propose a corrected candidate. Respond with a single JSON object conforming
to the same JSON Schema as before, and nothing else.
