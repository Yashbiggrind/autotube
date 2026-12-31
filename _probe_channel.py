import sys; sys.path.insert(0, r'C:\Users\Vansh\AutoTube')
try:
    import pipeline
    yt = getattr(pipeline, 'get_youtube', None) or getattr(pipeline, '_youtube', None)
    if callable(yt):
        svc = yt()
        r = svc.channels().list(part='snippet', mine=True).execute()
        if r.get('items'):
            c = r['items'][0]['snippet']
            print('CHANNEL:', c['title'])
            print('ID:', r['items'][0]['id'])
        else:
            print('no channel found')
    else:
        print('no get_youtube()/youtube() function found')
except Exception as e:
    print('probe failed:', e)
