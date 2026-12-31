import re
with open('pipeline.py', 'r', encoding='utf-8') as f:
    content = f.read()
content = content.replace('"model": "llama-3.3-70b-versatile"', '"model": "openai/gpt-oss-120b"')
with open('pipeline.py', 'w', encoding='utf-8') as f:
    f.write(content)
print("✅ Groq model updated to openai/gpt-oss-120b!")
