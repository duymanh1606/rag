from models_ai.get_embedding import get_vector_embedding
from models_ai.file_embedding import embed_chunks
import models_ai.vector_operators as vo
from models_ai.vector_ranker import rerank_results
from models_ai.results_filter import results_filter
from models_ai.generate_answer import generate_answer_with_citations
from models_ai.semantic_cache import get_semantic_cache, set_semantic_cache, get_semantic_collection
from src.services.cache_manager import get_exact_cache, set_exact_cache


def generate_answer(client, collection_name, question, mode):

    # L1: Redis exact cache
    # cached = get_exact_cache(question)
    # if cached:
    #     return cached

    vector_question = get_vector_embedding(question)
    
        
    # L2: Semantic cache (Qdrant similarity)
    sem_cached = get_semantic_cache(client, get_semantic_collection(collection_name), vector_question, question)
    if sem_cached:
        print("Answer based on previous answer:")
        # set_exact_cache(question, sem_cached)  # backfill L1
        return sem_cached

    # L3: Full RAG pipeline
    vector_results = vo.search_vectors(client, collection_name, vector_question)
    extended_results = vo.get_extended_results(client, collection_name, vector_results)
    reranked_results = rerank_results(question, extended_results)
    filtered_results = results_filter(reranked_results)
    answer = generate_answer_with_citations(filtered_results, question, mode)

    # Lưu vào cả L1 và L2
    set_exact_cache(question, answer)
    set_semantic_cache(client, get_semantic_collection(collection_name), question, answer)

    return answer
