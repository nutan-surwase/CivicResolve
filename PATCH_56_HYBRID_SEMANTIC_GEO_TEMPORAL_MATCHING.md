# Patch 56 – Hybrid Semantic, Geographical and Temporal Matching

## Changes
- Keeps the existing persistent Gemini/local dense-vector retrieval and semantic similarity threshold.
- Adds a hybrid relevance score that combines semantic similarity (70%), geographic text overlap (15%), temporal recency (10%), and category match (5%). Available signals are reweighted when optional metadata is missing.
- Uses citizen-provided location and extracted category during historical case retrieval.
- Uses historical submission timestamps with a two-year recency half-life. Older records remain eligible; recency is a ranking signal, not an exclusion rule.
- Adds per-result `semantic_score`, `geographic_score`, `temporal_score`, `category_match`, and `relevance_score` fields.
- Uses hybrid relevance for historical category voting and retrieval confidence components.
- Missing or unparseable location/date metadata is neutral.

## Geographic limitation
Geographic matching currently uses normalized text-token overlap across recorded locality/taluka/district strings. It does not geocode addresses, calculate physical distance, or validate administrative boundaries. A production deployment should use a verified geographic master and geocoding service where permitted.

## Temporal limitation
Temporal scoring ranks newer historical cases higher using an exponential decay with a 730-day half-life. It does not infer current events or guarantee that older resolutions remain valid.

## Validation
- Added tests for location/category reranking, recency ranking, and neutral behavior when metadata is missing.
- Backend suite: 185 passed.
- Python compilation: passed.
