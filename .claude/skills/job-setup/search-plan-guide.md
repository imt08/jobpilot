# Writing a search plan

A search plan is four lists in `profile/preferences.yaml -> search`: `keywords`, `include_title_words`,
`exclude_title_words` (plus `plan`, a short record of why). Write it from the person's knowledge base, for
whatever field they work in - not just tech.

## How the lists are used (so you know what each one does)
- `keywords` are searched on LinkedIn (full text: title AND description), Naukri and Cutshort (turned into page
  names like `golang-developer-jobs`). Company careers pages and YC ignore them. On LinkedIn every keyword is
  searched once per city, and LinkedIn starts blocking after too many requests - so keep it small (each extra
  keyword is another request per city, plus one per job it finds).
- `include_title_words`: a job title must contain at least one (substring match, case-insensitive).
  Empty = every title passes. This is the filter that can silently drop everything - be generous.
- `exclude_title_words`: a title containing any of these (whole word) is dropped before any AI reads it.
  This is the cheap way to avoid wasted fit checks.

## The pattern
A good keyword = the person's **specialism** + the **one thing that separates their jobs** in that field.

| Field | What separates jobs | Example keywords |
|---|---|---|
| Software | language / stack, then area | backend engineer golang, python developer, react developer |
| Data / analytics | tools, then domain | data analyst sql, power bi analyst, product analyst |
| Product | product type, industry | product manager fintech, associate product manager |
| Marketing | channel / specialty ("marketing" alone is too broad) | performance marketing, seo specialist, growth marketing, brand manager |
| Sales / business | motion, industry | account executive saas, business development manager, key account manager |
| Finance | area, qualification | fp&a analyst, credit analyst, chartered accountant, financial analyst |
| Design | discipline, main tool | product designer, ux designer figma |
| HR / ops | specialty | talent acquisition, hr business partner, supply chain analyst |
For a field not listed, apply the same pattern: what would a recruiter in that field type into a search box?

## Rules
1. 3-5 keywords in total. At least 1-2 BROAD ones (just the role, e.g. "backend engineer", "financial
   analyst") so the search never gets too narrow. Then 2-3 SPECIFIC ones built from the person's strongest,
   most-used skills in the knowledge base (skills.md / experience.md) - not skills they only touched.
2. No seniority words in keywords ("senior", "SDE II", "lead") - companies title levels inconsistently; the
   fit check handles seniority.
3. Use the spelling recruiters use: "golang" and "go developer" both appear - prefer the one with more hits;
   don't add both as separate keywords unless it's a top skill.
4. include_title_words: the role nouns of the field, generous (software: engineer, developer, sde, programmer;
   marketing: marketing, seo, growth, brand, content, campaign; finance: analyst, accountant, finance, fp&a ...).
   When unsure, add the word - a wrong include word costs nothing, a missing one hides jobs.
5. exclude_title_words: (a) levels clearly not theirs (intern, trainee / director, vp, head of - judge from
   experience_years), (b) neighbouring roles they don't want (sales for an engineer; sdet / qa for a developer),
   (c) for software, main languages they DON'T work in, as whole words (java, .net, php, ruby ...) - only if the
   knowledge base shows no real use of them. Never exclude something the knowledge base shows they've done.
   Add the spellings titles really use: ".net" AND "dot net" (with "c#"), "golang" AND "go developer".
   Symbols are fine (.net, c#, c++) - matching is whole-word, so "java" won't hit "JavaScript".
6. Never put the person's employer, name or anything private in keywords.

## Showing it to the person
Show current vs proposed side by side (if they have a current plan), with one line of reasoning per list, e.g.
- Keywords: "backend engineer", "software engineer" -> + "backend engineer golang", "python developer" (your two
  main languages in skills.md)
- Exclude: + java, .net, php (none in your experience; 4 of your 6 closed jobs last run were Java roles)
Ask "Use this? (or tell me what to change)". Save only after they agree. Then record it:
```yaml
search:
  plan: {made: <YYYY-MM-DD>, by: claude, why: "<one line>"}
```
Every user needs a reviewed plan before searching (doctor checks `plan`). If they look at your proposal and
prefer to keep their own lists, that's fine - save theirs and record `by: user` with their reason.
