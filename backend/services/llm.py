from groq import Groq
import anthropic
from core.config import settings
import json

groq_client = Groq(api_key=settings.GROQ_API_KEY)
anthropic_client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)

def analyze_error(log_content: str, failure_tag: str) -> dict:
    prompt = f"""
    Analyze the following CI/CD pipeline failure log.
    The failure has been categorized as: {failure_tag}.
    
    Log snippet:
    {log_content}
    
    Provide a JSON response with the following format exactly:
    {{
        "root_cause": "A concise explanation of why the build failed.",
        "suggested_fix": "A step-by-step recommendation to fix the issue."
    }}
    """
    
    try:
        response = groq_client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model=settings.GROQ_MODEL,
            response_format={"type": "json_object"}
        )
        result = response.choices[0].message.content
        return json.loads(result)
    except Exception as e:
        print(f"Groq API failed: {e}. Falling back to Anthropic.")
        return fallback_analyze_error(prompt)

def fallback_analyze_error(prompt: str) -> dict:
    try:
        response = anthropic_client.messages.create(
            model=settings.ANTHROPIC_MODEL,
            max_tokens=500,
            messages=[{"role": "user", "content": prompt}]
        )
        # Claude might not guarantee JSON formatting as strictly without specific system prompts,
        # but we assume it will follow instructions.
        result = response.content[0].text
        # Naive extraction of JSON block
        if "{" in result and "}" in result:
            start = result.find("{")
            end = result.rfind("}") + 1
            return json.loads(result[start:end])
        return {"root_cause": "Failed to parse LLM response.", "suggested_fix": ""}
    except Exception as e:
        print(f"Anthropic API also failed: {e}")
        return {"root_cause": "LLM analysis failed.", "suggested_fix": "Review the logs manually."}
