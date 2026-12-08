"""Storage of submissions. LocalStore (a directory) for tests; HubStore (a private dataset repo) in the Space.
Only the Space's own fine-grained token (write on the two datasets) is ever used here."""
import json, os, tempfile, threading
from pathlib import Path


class LocalStore:
    def __init__(self, root):
        self.root = Path(root); self.root.mkdir(parents=True, exist_ok=True); self._lock = threading.Lock()
    def put_bytes(self, name, data):
        p = self.root / name; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data)
    def put_file(self, name, path):
        self.put_bytes(name, Path(path).read_bytes())
    def get_bytes(self, name):
        p = self.root / name
        return p.read_bytes() if p.exists() else None
    def list(self, prefix):
        return sorted(str(p.relative_to(self.root)) for p in (self.root / prefix).rglob("*") if p.is_file()) if (self.root / prefix).exists() else []
    def delete(self, name):
        (self.root / name).unlink(missing_ok=True)


class HubStore:
    def __init__(self, repo, token):
        from huggingface_hub import HfApi
        self.repo, self.api, self._token = repo, HfApi(token=token), token
    def put_bytes(self, name, data):
        self.api.upload_file(path_or_fileobj=data, path_in_repo=name, repo_id=self.repo, repo_type="dataset", commit_message=f"add {name}")
    def put_file(self, name, path):
        self.api.upload_file(path_or_fileobj=str(path), path_in_repo=name, repo_id=self.repo, repo_type="dataset", commit_message=f"add {name}")
    def get_bytes(self, name):
        from huggingface_hub import hf_hub_download
        from huggingface_hub.errors import EntryNotFoundError
        try:
            with tempfile.TemporaryDirectory() as d:
                return Path(hf_hub_download(self.repo, name, repo_type="dataset", token=self._token, cache_dir=d, force_download=True)).read_bytes()
        except EntryNotFoundError:
            return None
    def list(self, prefix):
        return sorted(f for f in self.api.list_repo_files(self.repo, repo_type="dataset") if f.startswith(prefix))
    def delete(self, name):
        self.api.delete_file(name, repo_id=self.repo, repo_type="dataset", commit_message=f"remove {name}")


def get_json(store, name, default):
    raw = store.get_bytes(name)
    return json.loads(raw) if raw else default

def put_json(store, name, value):
    store.put_bytes(name, (json.dumps(value, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode("utf-8"))


class HttpStore:
    """The job's and approve.py's view of the private R2 bucket, through the Worker's narrow /job API (no R2 keys anywhere)."""
    def __init__(self, base, token):
        import httpx
        self.c = httpx.Client(base_url=base.rstrip("/"), headers={"authorization": "Bearer " + token}, timeout=120)
    def get_bytes(self, name):
        r = self.c.get("/job/get", params={"key": name})
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.content
    def put_bytes(self, name, data):
        self.c.put("/job/put", params={"key": name}, content=data).raise_for_status()
    def put_file(self, name, path):
        with open(path, "rb") as fh:
            self.c.put("/job/put", params={"key": name}, content=fh.read()).raise_for_status()
    def list(self, prefix):
        r = self.c.get("/job/list", params={"prefix": prefix}); r.raise_for_status()
        return sorted(k["key"] for k in r.json()["keys"])
    def delete(self, name):
        self.c.post("/job/delete", params={"key": name}).raise_for_status()
