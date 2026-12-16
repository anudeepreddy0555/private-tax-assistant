import json
import os
import socket
from pathlib import Path
import sys
from app import process

# Fail before reading stdin if the runtime attached an external network.
# Linux can expose inactive tunnel devices even with --network=none.
def interface_up(name):
    return int((Path('/sys/class/net') / name / 'flags').read_text(), 0) & 1

if {name for _, name in socket.if_nameindex() if interface_up(name)} != {'lo'}:
    sys.exit('Offline worker requires --network none')
if os.environ.get('OLLAMA_NO_CLOUD') != '1' or os.environ.get('OLLAMA_HOST') != '127.0.0.1:11439':
    sys.exit('Unsafe Ollama settings')
os.umask(0o077)
os.makedirs('/tmp/private', exist_ok=True)
try:
    result = process(json.load(sys.stdin))
except ValueError as error:
    result = dict(error=str(error))
print(json.dumps(result))
