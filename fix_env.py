import os
env_path = '.env'
lines = []
if os.path.exists(env_path):
    with open(env_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()

# Remove any broken PEXELS_API_KEY lines
lines = [line for line in lines if not line.startswith('PEXELS_API_KEY=')]

# Add it back perfectly at the end
lines.append('\nPEXELS_API_KEY=pending\n')

with open(env_path, 'w', encoding='utf-8') as f:
    f.writelines(lines)

print("✅ Fixed .env file perfectly!")
