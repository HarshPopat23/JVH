"""Loopback-only live preview with successful-build revision notifications."""

import hashlib
import io
import json
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .site import collect_inputs

RELOAD = b"""<script>(()=>{let seen=null;setInterval(async()=>{try{const r=await fetch('/__jvh_revision',{cache:'no-store'});const s=await r.json();if(seen!==null&&seen!==s.revision)location.reload();seen=s.revision}catch{}},700)})();</script>"""


class Watcher:
    def __init__(self, patterns, output, build, dependencies=()):
        self.patterns = patterns
        self.output = Path(output).resolve()
        self.build = build
        self.dependencies = list(dependencies)
        self.revision = 0
        self.error = ""
        self.signature = self.snapshot()

    def snapshot(self):
        paths = set(self.dependencies)
        # Missing or newly-created files change the signature, too.
        for pattern in self.patterns:
            try:
                paths.update(collect_inputs([pattern], self.output))
            except ValueError:
                paths.add(Path(pattern))
        values = []
        for path in sorted(paths):
            path = Path(path)
            try:
                values.append(
                    (str(path), hashlib.sha256(path.read_bytes()).hexdigest())
                )
            except OSError:
                values.append((str(path), None))
        return tuple(values)

    def tick(self):
        signature = self.snapshot()
        if signature == self.signature:
            return False
        self.signature = signature
        try:
            dependencies = self.build()
            if dependencies is not None:
                self.dependencies = list(dependencies)
            self.signature = self.snapshot()
            self.error = ""
            self.revision += 1
            return True
        except (ValueError, OSError, RuntimeError, MemoryError) as exc:
            self.error = str(exc)
            return False


def preview_server(directory, watcher, port=8000):
    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(directory), **kwargs)

        def log_message(self, *_):
            pass

        def send_head(self):
            if self.path.split("?")[0] == "/__jvh_revision":
                body = json.dumps(
                    {"revision": watcher.revision, "error": watcher.error}
                ).encode()
                mime = "application/json"
            else:
                path = Path(self.translate_path(self.path))
                if path.is_dir():
                    path /= "index.html"
                if path.suffix != ".html" or not path.is_file():
                    return super().send_head()
                body = path.read_bytes().replace(b"</body>", RELOAD + b"</body>")
                # This policy is only served locally; published files stay offline.
                body = body.replace(
                    b"default-src 'none';", b"default-src 'none'; connect-src 'self';"
                )
                mime = "text/html; charset=utf-8"
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return io.BytesIO(body)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def serve(args, options):
    from .publishing import load_publishing
    from .site import run

    def build():
        publishing = load_publishing(args)
        run(args, options, publishing)
        return (
            publishing.dependencies
            + [Path(path) for _, path in options.register]
            + [Path(path) for path in (options.contexts, options.keywords) if path]
        )

    dependencies = build()
    watcher = Watcher(args.schema, args.output, build, dependencies)
    stop = threading.Event()
    server = preview_server(args.output, watcher, args.port)

    def watch():
        while not stop.wait(0.5):
            previous = watcher.error
            if watcher.tick():
                print("JVH preview rebuilt", flush=True)
            elif watcher.error and watcher.error != previous:
                print(
                    f"jvh: rebuild failed; keeping previous site: {watcher.error}",
                    file=sys.stderr,
                )

    thread = threading.Thread(target=watch, daemon=True)
    thread.start()
    address = f"http://127.0.0.1:{server.server_port}/"
    print(address, flush=True)
    if args.open:
        from .cli import open_browser

        open_browser(address)
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        server.server_close()
        thread.join()
    return 0
