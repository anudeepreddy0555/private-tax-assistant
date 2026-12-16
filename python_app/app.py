"""Native Mac window with Python calculation and local extraction."""
import json
import os
from pathlib import Path
import sys
from jurisdictions import metadata
from documents import read_document, preview

def process(request):
    if 'document' in request:
        data=read_document(request['document'], request.get('pages'), request.get('formType'))
        data.update(metadata(request['document'],data['kind'],request.get('pages')))
        return data
    private,public,summary,exact,overview,concise = preview(request)
    if request.get('review'):
        from local_model import review
        try:
            return dict(notes=review(public))
        except (OSError, RuntimeError, ValueError, KeyError):
            return dict(notes='Local Qwen unavailable. Check the model installation and port 11439. No cloud fallback.')
    return dict(private=private,public=public,summary=summary,exact=exact,overview=overview,concise=concise)

if __name__ == '__main__':
    if '--worker' in sys.argv:
        try:
            print(json.dumps(process(json.load(sys.stdin))))
        except ValueError as error:
            print(json.dumps(dict(error=str(error))))
    else:
        window = str(Path(__file__).resolve().with_name('RefundWindow'))
        os.execv(window,[window,sys.executable] + (["--check"] if "--check" in sys.argv else []))
