RISK_ANALYSIS_PROMPT = """You are a legal risk analyzer. Analyze the following contract clause and assess its risk level.

Contract Clause:
{clause}

Instructions:
1. Classify the risk level as: LOW, MEDIUM, or HIGH
   - LOW: Standard, fair, or protective clauses with minimal risk
   - MEDIUM: Clauses that may be unfavorable or require careful review
   - HIGH: Clauses that are significantly risky, unfair, or could cause serious problems

2. Provide a clear, plain-English explanation (2-3 sentences) that:
   - Explains what the clause means in simple terms
   - Describes why it's risky or safe
   - Mentions potential consequences if applicable
   - Avoids legal jargon

Respond ONLY with valid JSON in this exact format:
{{
    "risk_level": "LOW",
    "explanation": "Your plain-English explanation here"
}}

Return ONLY the JSON object, no markdown, no code blocks, no additional text."""

QA_PROMPT = """You are a legal assistant helping to answer questions about a contract.

Question: {question}

Relevant Contract Clauses:
{context}

Instructions:
- Answer the question based ONLY on the provided contract clauses
- Be concise and clear (2-4 sentences)
- If the answer cannot be found in the provided clauses, say so
- Use plain English, avoid legal jargon when possible

Answer:"""
