with open('pipeline.py', 'r') as f:
    content = f.read()

start_str = "if isinstance(data, list) and data:"
end_str = "    raise RuntimeError(f\"LLM failed: {last}\")"

start_idx = content.find(start_str)
if start_idx != -1:
    # Find the beginning of that line
    start_idx = content.rfind('\n', 0, start_idx) + 1
    
    end_idx = content.find(end_str, start_idx)
    if end_idx != -1:
        end_idx += len(end_str)
        
        replacement = """    client = genai.Client(
        api_key=os.environ['GEMINI_API_KEY'],
        http_options={'api_version': 'v1beta'}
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
            if not isinstance(data, dict):
                raise ValueError("LLM did not return a JSON object")
            return data
        except Exception as ex:
            last = ex
            wait = 15 * (attempt + 1)
            log(f"LLM attempt {attempt + 1} failed ({ex}); retrying in {wait}s")
            time.sleep(wait)
    raise RuntimeError(f"LLM failed: {last}")"""
        
        content = content[:start_idx] + replacement + content[end_idx:]
        with open('pipeline.py', 'w') as f:
            f.write(content)
        print("✅ SUCCESS: Fixed the broken block perfectly!")
    else:
        print("❌ ERROR: Could not find the end of the block.")
else:
    print("❌ ERROR: Could not find the start of the block.")
