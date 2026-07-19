from models_ai.file_embedding import embed_chunks
from models_ai.file_sparse_embedding import embed_sparse_chunks

def get_vector_embedding(query):
    dense_vector = embed_chunks(query)
    sparse_vector = embed_sparse_chunks(query)

    if isinstance(dense_vector, list) and isinstance(dense_vector[0], list):
        dense_vector = dense_vector[0]

    if isinstance(sparse_vector, list) and isinstance(sparse_vector[0], list):
        sparse_vector = sparse_vector[0]
    
    return {
        'dense': dense_vector,
        'sparse': sparse_vector
    }