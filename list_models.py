"""
List the Gemini / Gemma models your GEMINI_API_KEY can call.
Output is printed and also saved to models_available.txt
"""
import json
import os
import urllib.request

key = os.environ.get("GEMINI_API_KEY")
if not key:
    raise SystemExit("GEMINI_API_KEY not found. Open a NEW command window after running setx.")

names = []
url = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000"
req = urllib.request.Request(url, headers={"x-goog-api-key": key})
with urllib.request.urlopen(req, timeout=60) as r:
    data = json.loads(r.read().decode())

for m in data.get("models", []):
    if "generateContent" not in m.get("supportedGenerationMethods", []):
        continue
    name = m["name"].replace("models/", "")
    if "gemini" not in name and "gemma" not in name:
        continue
    names.append(f"{name:45s} {m.get('displayName', '')}")

names.sort()
with open("models_available.txt", "w") as f:
    f.write("\n".join(names) + "\n")
print("\n".join(names))
print(f"\n{len(names)} models saved to models_available.txt")
