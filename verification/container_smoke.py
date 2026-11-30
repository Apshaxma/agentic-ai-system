"""Validate a locally built image and reopen its disposable volume on loopback."""

import argparse
import json
import subprocess
import time
from contextlib import contextmanager
from urllib.request import Request, urlopen
from uuid import uuid4


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True).strip()


def get(base, path, body=None):
    request = Request(base + path, data=body, headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=10) as response:
        return response.read(), response.headers


@contextmanager
def serving(image, name, volume):
    docker("run", "-d", "--name", name, "-p", "127.0.0.1::8000", "-v", f"{volume}:/data", image)
    try:
        base = "http://" + docker("port", name, "8000/tcp")
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            try:
                get(base, "/health")
                break
            except OSError:
                time.sleep(0.2)
        else:
            raise RuntimeError("Container startup exceeded 30 seconds")
        yield base
    except BaseException:
        subprocess.run(["docker", "logs", name], check=False)
        raise
    finally:
        docker("stop", name)
        docker("rm", name)


def smoke(image):
    name = f"agentic-verify-{uuid4().hex[:12]}"
    volume = docker("volume", "create", name + "-data")
    try:
        with serving(image, name, volume) as base:
            uid = docker("exec", name, "id", "-u")
            assert uid == "10001"
            frames, headers = get(base, "/run", b'{"example":true}')
            checkpoint = "/api/runs/" + headers["X-Run-ID"]
            before, _ = get(base, checkpoint)
            events = [
                json.loads(line[6:])
                for line in frames.splitlines()
                if line.startswith(b"data: ") and line != b"data: {}"
            ]
            assert events[-1]["kind"] == "run_finished" and events[-1]["status"] == "succeeded"
        with serving(image, name, volume) as base:
            after, _ = get(base, checkpoint)
            replay, _ = get(base, checkpoint + "/events")
            assert json.loads(before) == json.loads(after)
            # Heartbeats have no durable identity. Compare committed event payloads only.
            assert events == [
                json.loads(line[6:])
                for line in replay.splitlines()
                if line.startswith(b"data: ") and line != b"data: {}"
            ]
        return dict(
            image=docker("image", "inspect", image, "--format", "{{.Id}}"),
            uid=uid,
            events=len(events),
            recreated_checkpoint_and_replay_equal=True,
        )
    finally:
        docker("volume", "rm", volume)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image")
    print(json.dumps(smoke(parser.parse_args().image), indent=2))
