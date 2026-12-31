import re

with open('pipeline.py', 'r', encoding='utf-8') as f:
    content = f.read()

new_func = """def call_groq(prompt):
    import requests
    import json
    groq_key = os.environ.get("GROQ_API_KEY")
    if not groq_key:
        raise ValueError("GROQ_API_KEY not set")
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
    return r.json()["choices"][0]["message"]["content"]

def call_llm(prompt):
    from google import genai
    from google.genai import types
    import random
    import time

    client = genai.Client(
        api_key=os.environ.get("GEMINI_API_KEY"),
        http_options=types.HttpOptions(api_version='v1beta')
    )
    last_exception = None
    
    for attempt in range(5):
        try:
            r = client.models.generate_content(
                model=GEMINI_MODEL,
                contents=prompt,
                config={"response_mime_type": "application/json", "temperature": 0.9},
            )
            txt = re.sub(r"^```(?:json)?|```$", "", r.text.strip(), flags=re.M).strip()
            data = json.loads(txt)
            if isinstance(data, list) and data:
                data = data[0]
            return data
        except Exception as e:
            last_exception = e
            wait_time = (2 ** attempt) + random.uniform(0, 1)
            log(f"Gemini attempt {attempt + 1} failed ({e}); retrying in {wait_time:.1f}s")
            time.sleep(wait_time)
            
    log(f"Gemini failed completely. Falling back to Groq. Last error: {last_exception}")
    try:
        groq_resp = call_groq(prompt)
        txt = re.sub(r"^```(?:json)?|```$", "", groq_resp.strip(), flags=re.M).strip()
        data = json.loads(txt)
        if isinstance(data, list) and data:
            data = data[0]
        return data
    except Exception as groq_ex:
        raise RuntimeError(f"Both Gemini and Groq failed. Gemini: {last_exception}, Groq: {groq_ex}")
"""

pattern = re.compile(r'def call_llm\(prompt\):.*?(?=\ndef |\Z)', re.DOTALL)

if pattern.search(content):
    content = pattern.sub(new_func, content)
    with open('pipeline.py', 'w', encoding='utf-8') as f:
        f.write(content)
    print("✅ pipeline.py patched with Groq fallback!")
else:
    print("❌ Could not find 'def call_llm' to replace.")
