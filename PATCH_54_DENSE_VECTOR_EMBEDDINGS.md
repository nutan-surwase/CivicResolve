# Patch 54 — Dense Vector Embeddings with Gemini

## What changed
- Gemini retrieval now uses `RETRIEVAL_DOCUMENT` when embedding historical grievance records and `RETRIEVAL_QUERY` for incoming citizen complaints.
- Both sides use the configured `GEMINI_EMBED_MODEL` (default: `gemini-embedding-001`) and 768-dimensional output, then L2-normalize vectors before cosine-similarity retrieval.
- Persistent SQLite vector records remain separated by embedding mode, model name and corpus hash, preventing local hashed n-gram vectors from being mixed with Gemini dense vectors.
- If Gemini is not configured or its embedding request fails, the existing local fallback remains available and the retrieval mode is reported as local.

## Configuration
Set `GEMINI_API_KEY` in `backend/.env` to a valid Gemini API key. Optionally set `GEMINI_EMBED_MODEL` to a supported embedding model. Do not commit `.env` or expose the API key.

## Verification
- Added regression tests for retrieval task type, vector normalization, invalid task type and document embedding during history-index construction.
- Backend test suite: 179 passed.
- Python compilation passed.

## Limitation
A real Gemini API call requires a valid key and network access. Automated tests mock the API response; they verify request construction and vector handling, not live provider availability or real-world retrieval quality.
