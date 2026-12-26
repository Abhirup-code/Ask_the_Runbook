"""An error that names the wrong cause costs more time than no message at all."""

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from runbook.llm import LLMError, Ollama


@pytest.fixture
def ollama():
    """A stand-in server. Set .reply to (status, body)."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            status, body = self.server.reply
            self.send_response(status)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    yield server
    server.shutdown()
    thread.join()
    server.server_close()


def ask(server):
    with pytest.raises(LLMError) as caught:
        Ollama(f"http://127.0.0.1:{server.server_port}", "qwen2.5:7b").chat([], [])
    return str(caught.value)


def test_a_model_that_was_never_pulled_says_so(ollama):
    ollama.reply = (404, b'{"error": "model \'qwen2.5:7b\' not found"}')
    message = ask(ollama)
    assert "ollama pull qwen2.5:7b" in message
    assert "Could not reach" not in message


def test_another_refusal_passes_on_what_ollama_said(ollama):
    ollama.reply = (500, b'{"error": "out of memory"}')
    message = ask(ollama)
    assert "out of memory" in message and "ollama pull" not in message


def test_a_refusal_with_no_readable_body_still_has_the_status(ollama):
    ollama.reply = (502, b"<html>bad gateway</html>")
    assert "502" in ask(ollama)


def test_a_page_that_is_not_json_is_not_a_traceback(ollama):
    ollama.reply = (200, b"<html>hello</html>")
    assert "did not answer with JSON" in ask(ollama)
