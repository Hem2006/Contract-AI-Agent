import json
from typing import List, Dict, Optional, Tuple, Any
from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from langchain_core.messages import HumanMessage
from langchain_community.vectorstores import FAISS
#
# Allow imports from both:
#   - project root (python -m uvicorn backend.main:app)
#   - backend folder (python -m uvicorn main:app)
#
try:
    from backend.prompts import RISK_ANALYSIS_PROMPT, QA_PROMPT
except ImportError:
    from prompts import RISK_ANALYSIS_PROMPT, QA_PROMPT


class ContractStore:
    """In-memory store for contract vectorstores. Can be extended to use a database later."""

    def __init__(self):
        self._store: Dict[str, Tuple[FAISS, List[str]]] = {}

    def save(self, contract_id: str, vectorstore: FAISS, chunks: List[str]) -> None:
        """Save a contract's vectorstore and chunks."""
        self._store[contract_id] = (vectorstore, chunks)

    def get(self, contract_id: str) -> Optional[Tuple[FAISS, List[str]]]:
        """Retrieve a contract's vectorstore and chunks."""
        return self._store.get(contract_id)

    def clear(self, contract_id: str) -> None:
        """Remove a contract from the store."""
        self._store.pop(contract_id, None)


class AnalysisCache:
    """In-memory cache for analysis results. Keyed by document SHA-256 hash."""

    def __init__(self):
        self._cache: Dict[str, Dict[str, Any]] = {}

    def get(self, document_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve cached analysis result."""
        return self._cache.get(document_id)

    def set(self, document_id: str, result: Dict[str, Any]) -> None:
        """Store analysis result in cache."""
        self._cache[document_id] = result

    def clear(self, document_id: str) -> None:
        """Remove a cached result."""
        self._cache.pop(document_id, None)


# Global instances (can be replaced with database-backed stores later)
_contract_store = ContractStore()
_analysis_cache = AnalysisCache()


def create_embeddings(chunks: List[str], openai_api_key: str) -> FAISS:
    """Generate embeddings and store in FAISS."""
    embeddings = OpenAIEmbeddings(
        model="text-embedding-3-large",
        openai_api_key=openai_api_key
    )
    vectorstore = FAISS.from_texts(chunks, embeddings)
    return vectorstore


def analyze_clauses(chunks: List[str], openai_api_key: str) -> List[Dict]:
    """
    Analyze each clause for risk using GPT-4.
    Returns structured analysis with plain-English explanations.
    """
    llm = ChatOpenAI(
        model="gpt-5-nano",
        temperature=0,
        openai_api_key=openai_api_key
    )
    results = []

    for i, clause in enumerate(chunks):
        prompt = RISK_ANALYSIS_PROMPT.format(clause=clause)

        try:
            response = llm.invoke([HumanMessage(content=prompt)])
            response_text = response.content.strip()

            if response_text.startswith("```json"):
                response_text = response_text.replace("```json", "").replace("```", "").strip()
            elif response_text.startswith("```"):
                response_text = response_text.replace("```", "").strip()

            analysis = json.loads(response_text)
            risk_level = analysis.get("risk_level", "UNKNOWN")
            if risk_level not in ["LOW", "MEDIUM", "HIGH"]:
                risk_level = "UNKNOWN"

            results.append({
                "clause_index": i,
                "clause_text": clause[:200] + "..." if len(clause) > 200 else clause,
                "risk_level": risk_level,
                "explanation": analysis.get("explanation", "Unable to analyze this clause.")
            })
        except json.JSONDecodeError:
            results.append({
                "clause_index": i,
                "clause_text": clause[:200] + "..." if len(clause) > 200 else clause,
                "risk_level": "UNKNOWN",
                "explanation": "Unable to analyze this clause due to a parsing error."
            })
        except Exception as e:
            results.append({
                "clause_index": i,
                "clause_text": clause[:200] + "..." if len(clause) > 200 else clause,
                "risk_level": "UNKNOWN",
                "explanation": f"Error analyzing clause: {str(e)}"
            })

    return results


def calculate_overall_risk(clause_analyses: List[Dict]) -> Dict[str, Any]:
    """
    Calculate overall contract risk score from clause-level analyses.
    """
    if not clause_analyses:
        return {
            "overall_risk": "LOW",
            "risk_score": 0.0,
            "total_clauses_analyzed": 0
        }

    risk_mapping = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}
    risk_scores = [
        risk_mapping.get(analysis.get("risk_level", "LOW"), 1)
        for analysis in clause_analyses
    ]
    avg_score = sum(risk_scores) / len(risk_scores)

    if avg_score >= 2.3:
        overall_risk = "HIGH"
    elif avg_score >= 1.5:
        overall_risk = "MEDIUM"
    else:
        overall_risk = "LOW"

    return {
        "overall_risk": overall_risk,
        "risk_score": round(avg_score, 2),
        "total_clauses_analyzed": len(clause_analyses)
    }


def answer_question(
    question: str,
    vectorstore: FAISS,
    openai_api_key: str,
    k: int = 3
) -> str:
    """
    Answer a question using RAG retrieval from FAISS.
    """
    relevant_docs = vectorstore.similarity_search(question, k=k)
    relevant_clauses = [doc.page_content for doc in relevant_docs]

    if not relevant_clauses:
        return "I could not find any relevant information in the contract to answer this question."

    context = "\n\n---\n\n".join(relevant_clauses)
    llm = ChatOpenAI(
        model="gpt-5-nano",
        temperature=0,
        openai_api_key=openai_api_key
    )
    prompt = QA_PROMPT.format(question=question, context=context)

    try:
        response = llm.invoke([HumanMessage(content=prompt)])
        return response.content.strip()
    except Exception as e:
        raise Exception(f"Error generating answer: {str(e)}")


def get_contract_store() -> ContractStore:
    """Get the global contract store instance."""
    return _contract_store


def get_analysis_cache() -> AnalysisCache:
    """Get the global analysis cache instance."""
    return _analysis_cache


def cache_analysis_result(document_id: str, result: Dict[str, Any]) -> None:
    """Cache an analysis result by document ID."""
    _analysis_cache.set(document_id, result)
