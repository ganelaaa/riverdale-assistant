"""
STEP 2: Make an embedding for every chunk of Chapter 67.

What this does (following Vanessa's instructions):
  - Loads the pre-trained all-MiniLM-L6-v2 model from the sentence-transformers library.
  - Turns every chunk in data/chunks.json into an embedding (a list of 384 numbers
    that captures the meaning of the text).
  - Saves the embeddings locally to data/embeddings.npy.

Run it with:   python build_embeddings.py
The first run downloads the model (about 90 MB), so it needs internet once.
Run it again whenever you run prepare_data.py again.
"""

import json
import numpy as np
from sentence_transformers import SentenceTransformer

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
CHUNKS_FILE = "data/chunks.json"
EMBEDDINGS_FILE = "data/embeddings.npy"


def main():
    with open(CHUNKS_FILE, encoding="utf-8") as f:
        chunks = json.load(f)

    print(f"Loading the {MODEL_NAME} model...")
    model = SentenceTransformer(MODEL_NAME)

    print(f"Making embeddings for {len(chunks)} chunks...")
    texts = [c["text"] for c in chunks]
    # normalize_embeddings=True means cosine similarity is just a dot product later.
    embeddings = model.encode(texts, normalize_embeddings=True, show_progress_bar=True)

    np.save(EMBEDDINGS_FILE, embeddings.astype("float32"))
    print(f"Saved {embeddings.shape[0]} embeddings to {EMBEDDINGS_FILE}")


if __name__ == "__main__":
    main()
