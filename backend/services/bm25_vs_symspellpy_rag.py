# --- Install dependencies ---
# pip install faiss-cpu numpy rank-bm25 sentence-transformers symspellpy

import faiss
import numpy as np
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer
from symspellpy import SymSpell, Verbosity
import os
import time

# ------------------------------
# SAMPLE PRODUCT DATA
# ------------------------------
documents = [
    {"id": "P1", "title": "Apple iPhone 14 Pro Max", "desc": "Latest Apple iPhone with A16 Bionic chip and superior camera"},
    {"id": "P2", "title": "Samsung Galaxy S23", "desc": "Flagship Samsung smartphone with Snapdragon processor"},
    {"id": "P3", "title": "Sony WH-1000XM5 Headphones", "desc": "Noise cancelling wireless headphones with long battery life"},
    {"id": "P4", "title": "Apple MacBook Air M2", "desc": "Lightweight laptop with M2 chip and 18-hour battery"},
    {"id": "P5", "title": "Dell XPS 15", "desc": "High-performance laptop ideal for creators, with 4K display option"}
]

# ------------------------------
# BUILD EMBEDDING MODEL + INDEX
# ------------------------------
#model = SentenceTransformer("all-MiniLM-L6-v2")  # Fast + small
#model.save("miniLM")

# Load from disk
model = SentenceTransformer("miniLM")

corpus_texts = [d["title"] + " " + d["desc"] for d in documents]
corpus_embeddings = model.encode(corpus_texts, convert_to_numpy=True, show_progress_bar=False).astype("float32")

dimension = corpus_embeddings.shape[1]
faiss_index = faiss.IndexFlatIP(dimension)  # cosine-like if normalized
faiss.normalize_L2(corpus_embeddings)
faiss_index.add(corpus_embeddings)

# ------------------------------
# BM25 INDEX
# ------------------------------
tokenized_corpus = [text.lower().split() for text in corpus_texts]
bm25 = BM25Okapi(tokenized_corpus)

# ------------------------------
# SPELL CORRECTION WITH SYMSPELL
# ------------------------------
# Initialize SymSpell
sym_spell = SymSpell(max_dictionary_edit_distance=2, prefix_length=7)

# Build dictionary from catalog tokens (brands, categories, etc.)
for text in corpus_texts:
    for token in text.lower().split():
        sym_spell.create_dictionary_entry(token, 1)

def autocorrect_query(query):
    corrected_tokens = []
    for word in query.lower().split():
        suggestions = sym_spell.lookup(word, Verbosity.CLOSEST, max_edit_distance=2)
        if suggestions:
            corrected_tokens.append(suggestions[0].term)  # best candidate
        else:
            corrected_tokens.append(word)
    return " ".join(corrected_tokens)

# ------------------------------
# RRF (Reciprocal Rank Fusion)
# ------------------------------
def reciprocal_rank_fusion(bm25_results, faiss_results, k=60):
    scores = {}
    for results in [bm25_results, faiss_results]:
        for rank, doc_id in enumerate(results):
            scores[doc_id] = scores.get(doc_id, 0) + 1.0 / (k + rank + 1)
    return scores

# ------------------------------
# HYBRID SEARCH
# ------------------------------
def hybrid_search(query, top_k=3, autocorrect=True):
    original_query = query
    if autocorrect:
        start = time.perf_counter()
        query = autocorrect_query(query)
        end = time.perf_counter()
        elapsed_ms = (end - start) * 1000
        print(f"Elapsed autocorrect_query time: {elapsed_ms:.3f} ms")

    # BM25 retrieval
    tokenized_query = query.split()
    bm25_scores = bm25.get_scores(tokenized_query)
    bm25_ranked_ids = [documents[i]["id"] for i in np.argsort(bm25_scores)[::-1]]

    # FAISS retrieval
    q_emb = model.encode([query], convert_to_numpy=True).astype("float32")
    faiss.normalize_L2(q_emb)
    D, I = faiss_index.search(q_emb, top_k)
    faiss_ranked_ids = [documents[i]["id"] for i in I[0]]

    # Fusion
    fused_scores = reciprocal_rank_fusion(bm25_ranked_ids, faiss_ranked_ids)
    final_ranked = sorted(fused_scores.items(), key=lambda x: x[1], reverse=True)

    # Get top-k product docs
    results = [next(d for d in documents if d["id"] == doc_id) for doc_id, _ in final_ranked[:top_k]]

    return {
        "original_query": original_query,
        "corrected_query": query if query != original_query else None,
        "results": results
    }

# ------------------------------
# TESTING
# ------------------------------
q1 = "snap dragon"
output = hybrid_search(q1, top_k=3, autocorrect=True)

print(f"\n🔎 Original Query: {output['original_query']}")
if output["corrected_query"]:
    print(f"✅ Corrected to: {output['corrected_query']}\n")

for r in output["results"]:
    print(f"- {r['title']}: {r['desc']}")