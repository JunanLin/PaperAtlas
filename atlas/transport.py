"""Private SSH forward or direct tailnet access. No shell, tokens on disk or proxy discovery."""

import atexit
import http.client
import ipaddress
import json
import os
import re
import socket
import subprocess
import tempfile
import time
from pathlib import Path

import requests

REVIEW_TIMEOUT = 15 * 60


def address(config):
    host = config["station"].strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,252}", host):
        raise ValueError(
            "Enter a hostname or IPv4 address without a scheme, user or port."
        )
    port = int(config["strata_port"])
    if not 1 <= port <= 65535:
        raise ValueError("Invalid Strata port.")
    if config.get("route") == "tailscale":
        if ipaddress.ip_address(host) not in ipaddress.ip_network("100.64.0.0/10"):
            raise ValueError(
                "Direct mode requires the workstation Tailscale IPv4 address (100.64–100.127)."
            )
        return f"http://{host}:{port}/v1"
    if config.get("route") != "ssh":
        raise ValueError("Unknown connection mode.")
    user = config["ssh_user"]
    if not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*", user):
        raise ValueError("Enter the remote SSH username.")
    if not 1 <= int(config["ssh_port"]) <= 65535:
        raise ValueError("Invalid SSH port.")
    target = host if config.get("station_bind") else "127.0.0.1"
    return f"ssh://{user}@{host}:{config['ssh_port']}/{target}:{port}/v1"


class Tunnel:
    def __init__(self):
        self.proc = None
        self.folder = None
        self.destination = None
        self.retry = 0
        self.error = ""

    def live(self):
        return (
            self.proc is not None and self.proc.poll() is None and self.path.is_socket()
        )

    def stop(self):
        if self.proc is not None:
            if self.proc.poll() is None:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
                    self.proc.wait()
            self.proc.stderr.close()
            self.proc = None
        if self.folder:
            self.folder.cleanup()
            self.folder = None
        self.destination = None

    def start(self, cfg):
        dest = address(cfg)
        if self.destination == dest and self.live():
            return
        self.stop()
        self.folder = tempfile.TemporaryDirectory(prefix="atlas-", dir="/tmp")
        self.path = Path(self.folder.name) / "api"
        host = cfg["station"]
        target = host if cfg.get("station_bind") else "127.0.0.1"
        args = [
            "/usr/bin/ssh",
            "-NT",
            "-S",
            "none",
            "-o",
            "ControlMaster=no",
            "-o",
            "ForkAfterAuthentication=no",
            "-o",
            "BatchMode=yes",
            "-o",
            "StrictHostKeyChecking=yes",
            "-o",
            "ExitOnForwardFailure=yes",
            "-o",
            "ForwardAgent=no",
            "-o",
            "ConnectTimeout=9",
            "-o",
            "ServerAliveInterval=15",
            "-o",
            "ServerAliveCountMax=2",
            "-L",
            f"{self.path}:{target}:{cfg['strata_port']}",
            "-p",
            str(cfg["ssh_port"]),
            "-l",
            cfg["ssh_user"],
            host,
        ]
        self.proc = subprocess.Popen(
            args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            env={**os.environ, "SSH_ASKPASS_REQUIRE": "never"},
            start_new_session=True,
        )
        for _ in range(125):
            if self.live():
                self.destination = dest
                self.error = ""
                return
            if self.proc.poll() is not None:
                break
            time.sleep(0.1)
        error = (
            self.proc.stderr.read().decode(errors="replace")[-500:]
            if self.proc.poll() is not None
            else "Connection timed out"
        )
        self.stop()
        self.error = (
            "SSH failed. Check trusted host, SSH key or agent, and Tailscale. " + error
        )
        if "Permission denied" in error:
            self.error = (
                "SSH login rejected. Check the remote username and authorized key or SSH agent. This connection cannot prompt for a password. "
                + error
            )
        self.retry = time.monotonic() + 60
        raise ConnectionError(self.error)

    def request(self, cfg, headers, payload):
        self.start(cfg)
        timeout = cfg.get("review_timeout", REVIEW_TIMEOUT) if payload else 15
        conn = http.client.HTTPConnection(
            "127.0.0.1", cfg["strata_port"], timeout=timeout
        )
        try:
            conn.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            conn.sock.settimeout(timeout)
            conn.sock.connect(str(self.path))
            conn.request(
                "POST" if payload else "GET",
                "/v1/chat/completions" if payload else "/v1/models",
                json.dumps(payload).encode() if payload else None,
                headers,
            )
            response = conn.getresponse()
            if response.status != 200:
                raise ValueError(
                    f"Strata HTTP {response.status}. Check the API key and model."
                )
            return json.loads(response.read())
        except TimeoutError:
            self.stop()
            raise
        except (OSError, http.client.HTTPException) as exc:
            self.stop()
            raise ConnectionError(
                "No reply through SSH. Check Strata’s listening address and port, SSH forwarding permissions and model timeout."
            ) from exc
        finally:
            conn.close()


tunnel = Tunnel()
atexit.register(tunnel.stop)


def request(cfg, key, payload=None):
    url = address(cfg)
    if cfg.get("endpoint") != url:
        raise ValueError("Re-save the workstation connection before sending.")
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    if cfg["route"] == "ssh":
        return tunnel.request(cfg, headers, payload)
    with requests.Session() as session:
        session.trust_env = False
        r = session.request(
            "POST" if payload else "GET",
            url + ("/chat/completions" if payload else "/models"),
            headers=headers,
            json=payload,
            timeout=(6, cfg.get("review_timeout", REVIEW_TIMEOUT) if payload else 15),
            allow_redirects=False,
        )
        if r.status_code == 401:
            raise ValueError(
                "HTTP 401 · The service rejected API authentication. Check the server API key and port. Enter the raw key without Bearer, not an SSH or Tailscale key."
            )
        if r.status_code != 200:
            raise ValueError(
                f"Strata HTTP {r.status_code}. Check the key, address and port."
            )
        return r.json()
