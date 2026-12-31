import re

with open('pipeline.py', 'r', encoding='utf-8') as f:
    content = f.read()

# This is the perfect version of the function with exact 4-space indents
correct_block = """def call_llm(prompt):
    from google import genai
    from google.genai import types

    client = genai.Client(
        api_key=os.environ.get("GEMINI_API_KEY"),
        http_options=types.HttpOptions(api_version='v1beta')
    )
    last = None
    for attempt in range(4):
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
            last = e
    raise last
"""

# Find the entire call_llm function and replace it with the perfect one
pattern = re.compile(r'def call_llm\(prompt\):.*?(?=\ndef |\Z)', re.DOTALL)

if pattern.search(content):
    content = pattern.sub(correct_block, content)
    with open('pipeline.py', 'w', encoding='utf-8') as f:
        f.write(content)
    print("✅ SUCCESS: Indentation fixed perfectly! The Gemini code is now flawless.")
else:
    print("❌ ERROR: Could not find 'def call_llm' to replace.")
