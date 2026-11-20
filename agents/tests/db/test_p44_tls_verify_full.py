"""P4.4 G-B: sslmode=verify-full, as the staging tools compose it, really authenticates the server (local TLS server).

A throwaway CA and server certificates are generated, and a separate PostgreSQL is started with TLS. The connection
string goes through `with_tls()` exactly as a staging connection does. Expected: the right CA and host name connect over
TLS; a different CA, a certificate for another host name, or a server without TLS fail, with no fallback.
"""

from __future__ import annotations

import glob
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path

import psycopg
import pytest

from internpilot.targets import with_tls


def _pg_bin() -> Path | None:
    found = shutil.which("initdb")
    if found:
        return Path(found).parent
    cands = sorted(glob.glob("/usr/lib/postgresql/*/bin/initdb")) + sorted(glob.glob("/opt/homebrew/opt/postgresql*/bin/initdb"))
    return Path(cands[-1]).parent if cands else None


def _ssl(*args: str, cwd: Path) -> None:
    subprocess.run(["openssl", *args], cwd=cwd, check=True, capture_output=True)


def _make_pki(d: Path) -> None:
    _ssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=Test Root CA", "-keyout", "ca.key",
         "-out", "ca.crt", cwd=d)
    _ssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=Other Root CA", "-keyout", "other.key",
         "-out", "other.crt", cwd=d)
    for name, san in (("server", "DNS:localhost"), ("wrongname", "DNS:pooler.example.invalid")):
        _ssl("req", "-newkey", "rsa:2048", "-nodes", "-subj", f"/CN={san.split(':')[1]}", "-keyout", f"{name}.key",
             "-out", f"{name}.csr", cwd=d)
        (d / f"{name}.ext").write_text(f"subjectAltName={san}\n")
        _ssl("x509", "-req", "-in", f"{name}.csr", "-CA", "ca.crt", "-CAkey", "ca.key", "-CAcreateserial", "-days", "2",
             "-extfile", f"{name}.ext", "-out", f"{name}.crt", cwd=d)
        (d / f"{name}.key").chmod(0o600)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class _TlsServer:
    def __init__(self, pg_bin: Path, base: Path, cert: str | None):
        self.pg_bin, self.data, self.port = pg_bin, base / f"data-{cert or 'plain'}", _free_port()
        subprocess.run([str(pg_bin / "initdb"), "-D", str(self.data), "-U", "postgres", "--auth=trust", "-E", "UTF8"],
                       check=True, capture_output=True)
        opts = f"-c listen_addresses=127.0.0.1 -p {self.port} -k {base}"
        if cert:
            opts += f" -c ssl=on -c ssl_cert_file={base / (cert + '.crt')} -c ssl_key_file={base / (cert + '.key')}"
        subprocess.run([str(pg_bin / "pg_ctl"), "-D", str(self.data), "-o", opts, "-w", "-t", "30", "-l",
                        str(self.data / "log"), "start"], check=True, capture_output=True)

    def stop(self) -> None:
        subprocess.run([str(self.pg_bin / "pg_ctl"), "-D", str(self.data), "-m", "immediate", "stop"], capture_output=True,
                       check=False)


@pytest.fixture(scope="module")
def pki():
    pg_bin = _pg_bin()
    if pg_bin is None or shutil.which("openssl") is None:
        pytest.skip("needs initdb and openssl")
    base = Path(tempfile.mkdtemp(prefix="internpilot-tls-"))
    _make_pki(base)
    servers = {name: _TlsServer(pg_bin, base, cert) for name, cert in
               (("good", "server"), ("wrongname", "wrongname"), ("plain", None))}
    time.sleep(0.2)
    yield base, servers
    for s in servers.values():
        s.stop()
    shutil.rmtree(base, ignore_errors=True)


def _dsn(port: int) -> str:
    return f"postgresql://postgres@localhost:{port}/postgres?sslmode=verify-full"


def test_right_ca_and_host_name_connect_over_tls(pki):
    base, servers = pki
    with psycopg.connect(with_tls(_dsn(servers["good"].port), base / "ca.crt"), connect_timeout=5) as c:
        assert c.pgconn.ssl_in_use and c.execute("select ssl from pg_stat_ssl where pid = pg_backend_pid()").fetchone()[0]


def test_a_different_ca_is_refused(pki):
    base, servers = pki
    with pytest.raises(psycopg.OperationalError, match="certificate verify failed"):
        psycopg.connect(with_tls(_dsn(servers["good"].port), base / "other.crt"), connect_timeout=5)


def test_a_certificate_for_another_host_name_is_refused(pki):
    base, servers = pki
    with pytest.raises(psycopg.OperationalError, match="does not match host name"):
        psycopg.connect(with_tls(_dsn(servers["wrongname"].port), base / "ca.crt"), connect_timeout=5)


def test_a_server_without_tls_is_refused_not_used_in_plaintext(pki):
    base, servers = pki
    with pytest.raises(psycopg.OperationalError, match="(?i)ssl"):
        psycopg.connect(with_tls(_dsn(servers["plain"].port), base / "ca.crt"), connect_timeout=5)
