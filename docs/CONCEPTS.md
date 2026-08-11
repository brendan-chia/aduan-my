“Bounded revision or abstention” means the system may try to correct a generated draft only a limited number of times. If it still cannot produce a valid, properly cited draft, it stops and explains why instead of repeatedly asking the model or inventing an answer.

For example, validation can fail because:
- The model returned malformed structured output.
- A legal or procedural claim has no citation.
- A cited chunk ID was not among the retrieved sources.
- The draft contains information absent from the confirmed evidence.
- Required citation metadata is missing.

This loop has a fixed limit—for example, two revision attempts:



after step 1: what it teaches
1. The domain must not know about LangGraph because dispute validity, evidence integrity, money, citations, and case states are business concepts—not workflow-engine concepts. Keeping LangGraph outside means these rules remain testable, reusable, and unaffected by framework changes.

2. The models protect these invariants:
only the two supported dispute types are accepted;
case transitions are explicit and terminal states require closure timestamps;
approval means manual use only, never submission;
money uses Decimal, with floats rejected;
datetimes are timezone-aware;
original evidence text is preserved separately from normalized text;
supplied IDs must match their content;
source metadata retains explicit unknown page/effective-date values;
chunks require a page or section identity;
non-abstention route recommendations require citations;
unknown fields and vendor payloads cannot leak into domain records.

3. Stable IDs make later ingestion idempotent. The same normalized source, version, location, chunk position, and content produce the same SHA-256 identifier every time. Re-indexing unchanged guidance can therefore upsert the existing chunk rather than create duplicates. Material content or provenance changes produce a new ID, preserving traceability.


Step 3 
- FastEmbed is a lightweight, fast, Python library built for embedding generation.
- An embedding converts text into 384 numbers representing semantic features. The refund passage and “merchant rejected my request to return the payment” receive nearby vectors even though they do not use identical wording.
- Vector similarity measures how close those vectors are. AduanMY uses cosine similarity: vectors pointing in similar directions receive higher scores. A high score means semantic resemblance—not authority, legal correctness, or applicability.
- Top-k limits the result set. With --top-k 3, Qdrant returns the three highest-scoring candidates rather than every indexed chunk.

Step 4 - deterministic BM25 + dense retrieval with reciprocal-rank fusion, complete ranking diagnostics, and reproducible evaluation.

BM25 is a lexical search-ranking algorithm. It finds documents containing the same words as a query and scores them based on:
- Term frequency: repeated query terms can increase relevance, with diminishing returns.
- Inverse document frequency: rare terms matter more than common terms.
- Document length normalization: long documents are not automatically rewarded for containing more words.

Reciprocal Rank Fusion (RRF) combines results from multiple search methods using their ranking positions—not their incompatible raw scores.

In AduanMY:
1. Dense retrieval finds semantically similar passages.
2. BM25 finds exact word matches.
3. Duplicate chunk IDs are merged.
4. RRF contributions are added.
5. Results are sorted by fused score, with chunk ID providing deterministic tie-breaking.
6. The final top-k results are returned with ranking diagnostics and citation metadata.