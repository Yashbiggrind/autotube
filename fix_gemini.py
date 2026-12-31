import re
import os

with open('pipeline.py', 'r', encoding='utf-8') as f:
    content = f.read()

# This is the exact client initialization that Google's newest SDK requires
correct_client = """    from google import genai
    from google.genai import types

    client = genai.Client(
        api_key=os.environ.get("GEMINI_API_KEY"),
        http_options=types.HttpOptions(api_version='v1beta')
    )"""

# Replace whatever broken version is currently in the code with the correct one
# It looks for "from google import genai" and replaces the 5 lines after it
pattern = re.compile(r'from google import genai.*?client = genai\.Client\(.*?\)', re.DOTALL)

if pattern.search(content):
    content = pattern.sub(correct_client, content)
    with open('pipeline.py', 'w', encoding='utf-8') as f:
        f.write(content)
    print("✅ Code successfully repaired to use v1beta API!")
else:
    print("⚠️ Could not find the client setup to replace. It might already be correct or heavily modified.")

# 3. FIX THE ENV FILE
print("✅ Checking .env model...")
with open('.env', 'r') as f:
    env_content = f.read()
if 'GEMINI_MODEL=gemini-2.5-flash' not in env_content:
    env_content = re.sub(r'GEMINI_MODEL=.*', 'GEMINI_MODEL=gemini-2.5-flash', env_content)
    with open('.env', 'w') as f:
        f.write(env_content)
    print("✅ .env set to gemini-2.5-flash!")
else:
    print("✅ .env already has the correct model.")
