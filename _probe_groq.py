import requests
r = requests.post(
    'https://api.groq.com/openai/v1/chat/completions',
    headers={'Authorization': 'Bearer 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', 'Content-Type': 'application/json'},
    json={'model':'llama-3.3-70b-versatile',
          'messages':[{'role':'user','content':'Reply with exactly: GROQ_OK'}],
          'max_tokens':10, 'temperature':0},
    timeout=25)
print('status:', r.status_code)
try:
    j = r.json()
    if r.status_code == 200:
        print('content:', j['choices'][0]['message']['content'])
    else:
        print('error:', j.get('error',{}).get('message','?')[:200])
except Exception as e:
    print('body:', r.text[:200])
