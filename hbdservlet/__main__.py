"""Run the standalone HBDS query service."""

import argparse
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIServer, make_server

from .service import HBDServlet


class ThreadingServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data-root", default=".", help="Directory containing HBDS/")
    cli.add_argument("--host", default="127.0.0.1")
    cli.add_argument("--port", type=int, default=8000)
    args = cli.parse_args()
    with (
        HBDServlet(args.data_root) as service,
        make_server(args.host, args.port, service.wsgi_app, server_class=ThreadingServer) as server,
    ):
        print(f"HBDServlet listening on http://{args.host}:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
