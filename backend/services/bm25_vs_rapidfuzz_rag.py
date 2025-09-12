import faiss
import numpy as np
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer
from rapidfuzz import process
import time

# ------------------------------
# SAMPLE PRODUCT DATA (extend with your catalog)
# ------------------------------
documents = [
    {"id": "P1", "title": "Apple iPhone 14 Pro Max", "desc": "Latest Apple iPhone with A16 Bionic chip and superior camera"},
    {"id": "P2", "title": "Samsung Galaxy S23", "desc": "Flagship Samsung smartphone with Snapdragon processor"},
    {"id": "P3", "title": "Sony WH-1000XM5 Headphones", "desc": "Noise cancelling wireless headphones with long battery life"},
    {"id": "P4", "title": "Apple MacBook Air M2", "desc": "Lightweight laptop with M2 chip and 18-hour battery"},
    {"id": "P5", "title": "Dell XPS 15", "desc": "High-performance laptop ideal for creators, with 4K display option"}
]

#model = SentenceTransformer("all-MiniLM-L6-v2")  # Fast + small
#model.save("miniLM")

# Load from disk
model = SentenceTransformer("miniLM")

corpus_texts = [d["title"] + " " + d["desc"] for d in documents]

# Encode embeddings
corpus_embeddings = model.encode(corpus_texts, convert_to_numpy=True, show_progress_bar=False).astype("float32")

# ------------------------------
# BUILD FAISS INDEX
# ------------------------------
dimension = corpus_embeddings.shape[1]
faiss_index = faiss.IndexFlatIP(dimension)  # inner product (cosine-like if normalized)
faiss.normalize_L2(corpus_embeddings)
faiss_index.add(corpus_embeddings)

# ------------------------------
# BUILD BM25 INDEX
# ------------------------------
tokenized_corpus = [text.lower().split() for text in corpus_texts]
bm25 = BM25Okapi(tokenized_corpus)

# ------------------------------
# AUTOCORRECT LAYER USING RAPIDFUZZ
# ------------------------------
# Build dictionary of "known words" from product catalog
start_catalog_vocabulary = time.perf_counter()
catalog_vocabulary = set()
for text in corpus_texts:
    for token in text.lower().split():
        catalog_vocabulary.add(token)
catalog_vocabulary = list(catalog_vocabulary)  # list for searching

end_start_catalog_vocabulary = time.perf_counter()

print(f"Elapsed catalog_vocabulary time: {end_start_catalog_vocabulary - start_catalog_vocabulary} seconds")

#print("catalog_vocabulary : ",catalog_vocabulary)

def autocorrect_word(word, vocab, threshold=80):
    """Correct one word based on similarity to product vocab."""
    match, score, _ = process.extractOne(word, vocab)
    if score >= threshold:
        return match
    return word

def autocorrect_query(query):
    tokens = query.lower().split()
    corrected_tokens = [autocorrect_word(w, catalog_vocabulary) for w in tokens]
    return " ".join(corrected_tokens)

# ------------------------------
# RRF Fusion
# ------------------------------
def reciprocal_rank_fusion(bm25_results, faiss_results, k=60):
    scores = {}
    for results in [bm25_results, faiss_results]:
        for rank, doc_id in enumerate(results):
            scores[doc_id] = scores.get(doc_id, 0) + 1.0 / (k + rank + 1)
    return scores

# ------------------------------
# HYBRID SEARCH PIPELINE
# ------------------------------
def hybrid_search(query, top_k=3, autocorrect=True):
    original_query = query
    if autocorrect:
        start = time.perf_counter()
        query = autocorrect_query(query)
        end = time.perf_counter()
        elapsed_ms = (end - start) * 1000
        print(f"Elapsed autocorrect_query time: {elapsed_ms:.3f} ms")

    # --- BM25 retrieval ---
    tokenized_query = query.split()
    bm25_scores = bm25.get_scores(tokenized_query)
    bm25_ranked = [documents[i]["id"] for i in np.argsort(bm25_scores)[::-1]]

    # --- FAISS retrieval ---
    q_emb = model.encode([query], convert_to_numpy=True).astype("float32")
    faiss.normalize_L2(q_emb)
    D, I = faiss_index.search(q_emb, top_k)
    faiss_ranked = [documents[i]["id"] for i in I[0]]

    # --- Fusion ---
    fused_scores = reciprocal_rank_fusion(bm25_ranked, faiss_ranked)
    final_ranked = sorted(fused_scores.items(), key=lambda x: x[1], reverse=True)

    results = [next(d for d in documents if d["id"] == doc_id) for doc_id, _ in final_ranked[:top_k]]

    return {
        "original_query": original_query,
        "corrected_query": query if query != original_query else None,
        "results": results
    }

# ------------------------------
# TEST QUERIES
# ------------------------------
q1 = "snapp dragon"
output = hybrid_search(q1, top_k=3)

print(f"\n🔎 Original Query: {output['original_query']}")
if output["corrected_query"]:
    print(f"✅ Corrected to: {output['corrected_query']}\n")

for r in output["results"]:
    print(f"- {r['title']}: {r['desc']}")