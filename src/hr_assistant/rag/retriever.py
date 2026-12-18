from hr_assistant.config import settings
from hr_assistant.security.authorization import Authorizer
from hr_assistant.security.identity import Identity


def _embeddings():
    from langchain_openai import OpenAIEmbeddings
    if not settings.openai_api_key: raise RuntimeError("OPENAI_API_KEY is required for handbook embedding")
    return OpenAIEmbeddings(model=settings.openai_embedding_model,api_key=settings.openai_api_key)


def build_vector_store(documents=None, collection_name=None):
    from chromadb import PersistentClient
    from langchain_chroma import Chroma
    from hr_assistant.rag.store_lifecycle import active_collection_name

    name=collection_name or active_collection_name()
    # Do not let LangChain silently create an empty production collection if the
    # active pointer or persistent store is damaged.
    PersistentClient(path=settings.vectorstore_path).get_collection(name)
    return Chroma(collection_name=name,persist_directory=settings.vectorstore_path,embedding_function=_embeddings(),create_collection_if_not_exists=False)

def ingest():
    """Compatibility entry point that now uses the safe staged rebuild workflow."""
    from hr_assistant.rag.rebuild import rebuild_and_promote

    return rebuild_and_promote()["chunk_count"]

def _tier_filter(tiers: set[str]):
    return {"access_tier":{"$in":sorted(tiers)}} if len(tiers)>1 else {"access_tier":next(iter(tiers))}

def search(query: str, identity: Identity, top_k: int=5, threshold: float=0.25, collection_name=None):
    from hr_assistant.database.connection import connect
    db=connect()
    try:
        auth=Authorizer(db)
        tiers=auth.handbook_tiers(identity)
    finally:
        db.close()
    if not tiers: return []
    store=build_vector_store(collection_name=collection_name)
    filt=_tier_filter(tiers)
    results=store.similarity_search_with_relevance_scores(query,k=max(1,min(top_k,8)),filter=filt)
    return [{"text":d.page_content,"metadata":d.metadata} for d,score in results if score>=threshold]

def lookup_policy(policy_id: str, identity: Identity, collection_name=None):
    from hr_assistant.database.connection import connect
    auth=Authorizer(connect()); tiers=auth.handbook_tiers(identity)
    if not tiers: return []
    db=connect()
    try:
        row=db.execute("SELECT 1 FROM handbook_sections WHERE policy_id=? AND access_tier IN ("+','.join('?' for _ in tiers)+")",(policy_id,*sorted(tiers))).fetchone()
        if not row: return []
    finally: db.close()
    store=build_vector_store(collection_name=collection_name)
    where={"$and":[{"policy_id":policy_id},_tier_filter(tiers)]}
    docs=store.get(where=where,include=["documents","metadatas"])
    return [{"text":txt,"metadata":meta} for txt,meta in zip(docs.get("documents",[]),docs.get("metadatas",[]))]
