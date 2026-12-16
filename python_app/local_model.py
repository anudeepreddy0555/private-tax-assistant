"""Run one local review with a dedicated, short-lived Ollama process."""
import http.client
import json
from pathlib import Path
import socket
import sys
import subprocess
import time

ROOT = Path(__file__).resolve().parent.parent
MODEL = 'qwen3-vl:8b'

def request(path, body=None):
    client = http.client.HTTPConnection('127.0.0.1', 11439, timeout=420)
    try:
        client.request('POST' if body else 'GET',path,json.dumps(body) if body else None,
                       {'Content-Type':'application/json'})
        response = client.getresponse()
        if response.status != 200:
            raise RuntimeError('Local API unavailable')
        return json.load(response)
    finally:
        client.close()

def review(question):
    # Refuse to reuse any pre-existing server, including a download in progress.
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        probe.bind(('127.0.0.1', 11439))
    command = (['/usr/bin/ollama','serve'] if sys.platform == 'linux'
               else ['/bin/bash',str(ROOT/'ollama-local.sh'),'serve'])
    with subprocess.Popen(command,
                          stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL) as server:
        try:
            for _ in range(100):
                time.sleep(.15)
                if server.poll() is not None:
                    raise RuntimeError('Local server stopped')
                try:
                    tags = request('/api/tags')
                    break
                except ConnectionRefusedError:
                    continue
            else:
                raise RuntimeError('Local startup timed out')
            if server.poll() is not None or MODEL not in [m['name'] for m in tags['models']]:
                raise RuntimeError('Local model unavailable')
            result = request('/api/generate', {
                'model': MODEL, 'stream': False, 'raw': True, 'keep_alive': 0,
                'format': {'type':'object','properties':{
                    k:{'type':'string','maxLength':180} for k in ('first','second','third')},
                    'required':['first','second','third'],'additionalProperties':False},
                'options': {'num_predict':500,'temperature':0},
                'prompt': ('<|im_start|>system\nReturn JSON with first, second and third question strings. '
                           'Ask three brief questions clarifying missing assumptions without calculating tax '
                           'or requesting personal identifiers.<|im_end|>\n<|im_start|>user\n'
                           + question + '<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n')})
            content = json.loads(result['response'])
            return '\n'.join(f'{i}. {content[k]}' for i,k in enumerate(('first','second','third'),1))
        finally:
            if server.poll() is None:
                server.terminate()
                try:
                    server.wait(10)
                except subprocess.TimeoutExpired:
                    server.kill()
