"""Install wheels into an isolated second application and exercise its public interfaces."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from wsgiref.simple_server import make_server
from wsgiref.util import shift_path_info


def query(url, model, text):
    payload = json.dumps({"text": text}).encode()
    request = Request(
        f"{url}/api/models/{model}/query", data=payload, headers={"Content-Type": "application/json"}
    )
    try:
        response = urlopen(request, timeout=10)
    except HTTPError as error:
        response = error
    with response:
        return response.status, json.load(response)


def host_checks(data_root):
    import hbdservlet
    from hbdservlet import HBDServlet, QueryError

    assert Path(hbdservlet.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
    model = "hyperclass_mail_Carrier_with_links.json"
    text = """QUERY HYPER "Mail"'CONT;"""
    invalid = """QUERY EMPTY(object)'CONT;"""
    with HBDServlet(data_root) as service:
        expected = service.query(model, text)
        assert {r["name"] for r in expected["results"][0]["items"]} == {"Letter", "Package"}
        try:
            service.query(model, invalid)
        except QueryError as exc:
            error = (
                exc.status,
                {"ok": False, "error": dict(code=exc.code, message=exc.message, **exc.details)},
            )
        else:
            raise AssertionError("Invalid functor chain was accepted")

        def application(environ, start_response):
            assert shift_path_info(environ) == "queries"
            return service.wsgi_app(environ, start_response)

        with make_server("127.0.0.1", 0, application) as server:
            worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
            worker.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/queries"
                assert query(url, model, text) == (200, expected)
                assert query(url, model, invalid) == error
            finally:
                server.shutdown()
                worker.join()
        process = subprocess.Popen(
            [sys.executable, "-I", "-m", "hbdservlet", "--port", "0", "--data-root", str(data_root)],
            stdout=subprocess.PIPE,
            text=True,
        )
        try:
            url = process.stdout.readline().strip().removeprefix("HBDServlet listening on ")
            assert query(url, model, text) == (200, expected)
            assert query(url, model, invalid) == error
        finally:
            process.terminate()
            process.wait(timeout=10)
    print("Installed wheel passed Python, mounted WSGI and standalone HTTP checks.")


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("wheel_dir", nargs="?", type=Path, help="Wheel directory from python -m pip wheel .")
    args.add_argument("--host-data-root", type=Path, help=argparse.SUPPRESS)
    options = args.parse_args()
    if options.host_data_root:
        host_checks(options.host_data_root)
        return
    if not options.wheel_dir:
        args.error("Provide the directory containing the service and runtime wheels")
    wheels = options.wheel_dir.resolve()
    with tempfile.TemporaryDirectory(prefix="hbdservlet-host-") as folder:
        host = Path(folder)
        env = host / "venv"
        subprocess.run([sys.executable, "-m", "venv", str(env)], cwd=host, check=True)
        python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        subprocess.run(
            [
                str(python),
                "-I",
                "-m",
                "pip",
                "install",
                "--no-index",
                "--find-links",
                str(wheels),
                "openbexi-hbdservlet",
            ],
            cwd=host,
            check=True,
        )
        script = Path(__file__).resolve()
        shutil.copyfile(script, host / "host.py")
        subprocess.run(
            [str(python), "-I", "host.py", "--host-data-root", str(script.parents[2])],
            cwd=host,
            check=True,
            timeout=60,
        )


if __name__ == "__main__":
    main()
