from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json,time,os
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_POST(self):
        n=int(self.headers.get('Content-Length','0')); self.rfile.read(n)
        surface = ({'type': 'form' if os.environ.get('FIXTURE_REVISION_FORM') == '1' else 'control', 'title': 'Fixture kontrol', 'fields': [
            {'kind': 'slider', 'bind': 'antal', 'label': 'Fixture antal', 'min': 0, 'max': 100, 'step': 1, 'value': 10}]}
            if os.environ.get('FIXTURE_REVISION_UNAVAILABLE') == '1' else
            {'type': 'box', 'title': 'Fixture overblik', 'children': [
            {'type': 'stats', 'items': [{'label': 'Fixture total', 'value': '42'}]},
            {'type': 'callout', 'body': 'Fixture færdig'}]}
            if os.environ.get('FIXTURE_BOX') == '1' else
            {'type': 'stats', 'items': [{'label': 'Fixture total', 'value': '42'}]})
        outer = '````' if os.environ.get('FIXTURE_MARKDOWN_BACKTICKS') == '1' else '~~~'
        example = (outer + 'markdown\n```jarvis-ui\n{"type":"stats","items":[{"label":"Eksempel i kode","value":"99"}]}\n```\n' + outer + '\n\n'
                   if os.environ.get('FIXTURE_MARKDOWN_EXAMPLE') == '1' else '')
        if os.environ.get('FIXTURE_MARKDOWN_INLINE') == '1':
            example = 'Eksempel: ```` ```jarvis-ui {"type":"stats","items":[{"label":"Eksempel i kode","value":"99"}]} ``` ```` her.\n\n'
        if os.environ.get('FIXTURE_MARKDOWN_UNMATCHED') == '1':
            example = 'Eksempel med `umatchet citat.\n\n'
        if os.environ.get('FIXTURE_MARKDOWN_INDENTED') == '1':
            example = '    ```jarvis-ui\n    {"type":"stats","items":[{"label":"Eksempel i kode","value":"99"}]}\n    ```\n\n'
        blocks=['Fixture answer.\n\n', example, '```jarvis-ui\n',json.dumps(surface, ensure_ascii=False, separators=(',', ':')),'\n```\n']
        self.send_response(200); self.send_header('Content-Type','application/x-ndjson'); self.end_headers()
        for delta in blocks:
            self.wfile.write((json.dumps({'message':{'content':delta},'done':False})+'\n').encode()); self.wfile.flush(); time.sleep(.15)
        # Keep the synthetic run active long enough to observe a bounded ack;
        # short runs and late reports must still be tested separately.
        if os.environ.get('FIXTURE_RENDER_ACK') == '1':
            time.sleep(.1 if os.environ.get('FIXTURE_LATE_RENDER_FAILURE') == '1' else 3.0)
        self.wfile.write(b'{"message":{},"done":true}\n'); self.wfile.flush()
ThreadingHTTPServer(('127.0.0.1',18100),Handler).serve_forever()
