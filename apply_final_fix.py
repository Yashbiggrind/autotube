import re

with open('pipeline.py', 'r', encoding='utf-8') as f:
    content = f.read()

new_func = """def call_llm(prompt):
    import requests
    import json
    import os

    # --- Provider 1: Gemini ---
    try:
        from google import genai
        from google.genai import types
        client = genai.Client(
            api_key=os.environ.get("GEMINI_API_KEY"),
            http_options=types.HttpOptions(api_version='v1beta')
        )
        r = client.models.generate_content(
            model=os.environ.get("GEMINI_MODEL", "gemini-3.8-flash"),
            contents=prompt,
            config={"response_mime_type": "application/json", "temperature": 0.9},
        )
        txt = re.sub(r"^```(?:json)?|```$", "", r.text.strip(), flags=re.M).strip()
        return json.loads(txt)
    except Exception as e:
        log(f"Gemini failed: {e}. Falling back to Groq...")

    # --- Provider 2: Groq ---
    try:
        groq_key = os.environ.get("GROQ_API_KEY")
        url = "https://api.groq.com/openai/v1/chat/completions"
        headers = {"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"}
        data = {
            "model": "llama-3.3-70b-versatile",
            "messages": [{"role": "user", "content": prompt}],
            "response_format": {"type": "json_object"},
            "temperature": 0.9
        }
        r = requests.post(url, headers=headers, json=data, timeout=60)
        r.raise_for_status()
        txt = re.sub(r"^```(?:json)?|```$", "", r.json()["choices"][0]["message"]["content"].strip(), flags=re.M).strip()
        return json.loads(txt)
    except Exception as e:
        log(f"Groq failed: {e}. Falling back to OpenRouter...")

    # --- Provider 3: OpenRouter ---
    try:
        or_key = os.environ.get("OPENROUTER_API_KEY")
        url = "https://openrouter.ai/api/v1/chat/completions"
        headers = {"Authorization": f"Bearer {or_key}", "Content-Type": "application/json"}
        data = {
            "model": "openrouter/free", 
            "messages": [{"role": "user", "content": prompt}],
            "response_format": {"type": "json_object"}
        }
        r = requests.post(url, headers=headers, json=data, timeout=60)
        r.raise_for_status()
        txt = re.sub(r"^```(?:json)?|```$", "", r.json()["choices"][0]["message"]["content"].strip(), flags=re.M).strip()
        return json.loads(txt)
    except Exception as e:
        log(f"OpenRouter failed: {e}.")

    raise RuntimeError("All 3 AI providers (Gemini, Groq, OpenRouter) failed. Check keys and internet.")
"""

pattern = re.compile(r'def call_llm\(prompt\):.*?(?=\ndef |\Z)', re.DOTALL)

if pattern.search(content):
    content = pattern.sub(new_func, content)
    with open('pipeline.py', 'w', encoding='utf-8') as f:
        f.write(content)
    print("✅ pipeline.py patched perfectly with 3-provider fallback!")
else:
    print("❌ Could not find 'def call_llm' to replace.")
