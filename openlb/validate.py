"""Safe handling of an uploaded ZIP and of the form fields. Nothing in an upload is executed, rendered or trusted."""
import hashlib, json, re, stat, unicodedata, zipfile
from pathlib import Path, PurePosixPath
from . import config

BAD_TEXT = re.compile(r"[<>\x00-\x08\x0b\x0c\x0e-\x1f‪-‮⁦-⁩]")
SAFE_VERSION = re.compile(r"[A-Za-z0-9._+\- ]+")


class Refused(ValueError):
    """A submission problem the submitter can read and fix."""


def system_id(form):
    def slug(text):
        normalized = unicodedata.normalize("NFKC", text).lower()
        return re.sub(r"[^a-z0-9א-ת]+", "-", normalized).strip("-") or "x"

    return f"{slug(form['name'])}-{slug(form['version'])}"


def clean(value, label, maximum, required=True):
    value = (value or "").strip()
    value = re.sub(r"\s+", " ", value)
    if required and not value:
        raise Refused(f"{label}: required")
    if len(value) > maximum:
        raise Refused(f"{label}: at most {maximum} characters")
    if BAD_TEXT.search(value):
        raise Refused(f"{label}: no < > or control characters")
    return value


def check_form(f, set_keys):
    out = {
        "name": clean(f.get("name"), "System name", config.NAME_MAX),
        "version": clean(f.get("version"), "Version", config.VERSION_MAX),
        "settings": clean(f.get("settings"), "Settings and command or container", config.SETTINGS_MAX),
        "by": clean(f.get("by"), "Name to show", config.BY_MAX),
        "contact": clean(f.get("contact"), "Contact", config.CONTACT_MAX, required=False),
    }
    if not SAFE_VERSION.fullmatch(out["version"]):
        raise Refused("Version: letters, digits and . _ + - only")
    for key, allowed, label in (("type", config.TYPES, "Type"), ("run", config.RUNS, "Where it runs")):
        if f.get(key) not in allowed:
            raise Refused(f"{label}: choose one of {', '.join(allowed)}")
        out[key] = f[key]
    declarations = f.get("trained")
    if not isinstance(declarations, dict) or set(declarations) != set(set_keys):
        raise Refused("A training declaration is required for every uploaded set")
    for key, declaration in declarations.items():
        if declaration not in config.TRAINED:
            label = config.SETS.get(key, {}).get("en", key)
            raise Refused(f"{label}: declare training as yes, no or not known")
    out["trained"] = declarations
    params = f.get("params")
    if params in (None, ""):
        out["params"] = None
    else:
        try:
            out["params"] = int(params)
        except (TypeError, ValueError):
            raise Refused("Size: a whole number of parameters, or leave empty") from None
        if not 0 < out["params"] < 10**13:
            raise Refused("Size: out of range")
    if f.get("consent") is not True:
        raise Refused("Tick the box: the outputs are published under CC0")
    out["consent"] = True
    return out


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def unpack(zip_path, dest, expected_names, missing_names=None):
    """Unpack a submission ZIP into dest after strict checks. Returns the directory of the carrier .txt files.
    Any problem raises Refused with a message the submitter can act on."""
    zip_path, dest = Path(zip_path), Path(dest)
    if zip_path.stat().st_size > config.MAX_UPLOAD_BYTES:
        raise Refused(f"Upload larger than {config.MAX_UPLOAD_BYTES // 2**20} MB")
    try:
        zf = zipfile.ZipFile(zip_path)
    except zipfile.BadZipFile:
        raise Refused("Not a ZIP file") from None
    with zf:
        infos = [i for i in zf.infolist() if not i.is_dir()]
        if len(infos) > config.MAX_MEMBERS:
            raise Refused("Too many files in the ZIP")
        if sum(i.file_size for i in infos) > config.MAX_UNZIPPED_BYTES:
            raise Refused("The ZIP unpacks to more than the allowed size")
        names = {}
        for i in infos:
            p = PurePosixPath(i.filename)
            if p.is_absolute() or ".." in p.parts or "\\" in i.filename or "\x00" in i.filename:
                raise Refused("Unsafe path in the ZIP")
            if stat.S_ISLNK(i.external_attr >> 16):
                raise Refused("Links are not allowed in the ZIP")
            if i.flag_bits & 0x1:
                raise Refused("Encrypted ZIPs are not accepted")
            if i.file_size > config.MAX_MEMBER_BYTES:
                raise Refused(f"{p.name} is larger than {config.MAX_MEMBER_BYTES // 2**20} MB")
            base = p.name
            if base in names:
                raise Refused(f"Two files named {base}")
            names[base] = i
        expected = set(expected_names)
        extra = sorted(i.filename for base, i in names.items() if base not in expected)
        if extra:
            listed = ", ".join(repr(name) for name in extra[:5])
            if len(extra) > 5:
                listed += ", ..."
            raise Refused(f"Unexpected files in the ZIP: {listed}. Include only the expected image ID .txt files.")
        missing = sorted(expected - set(names))
        if missing_names is not None:
            missing_names.extend(missing)
        dest.mkdir(parents=True, exist_ok=True)
        total = 0
        for base, i in names.items():
            with zf.open(i) as src, open(dest / base, "wb") as out:
                n = 0
                for block in iter(lambda: src.read(1 << 16), b""):
                    n += len(block); total += len(block)
                    if n > config.MAX_MEMBER_BYTES or total > config.MAX_UNZIPPED_BYTES:
                        raise Refused("A file unpacks larger than declared")
                    out.write(block)
            try:
                (dest / base).read_bytes().decode("utf-8")
            except UnicodeDecodeError:
                raise Refused(f"{base} is not UTF-8") from None
        for base in missing:
            (dest / base).write_bytes(b"")
    return dest


def write_metadata(directory, form):
    meta = {"reader": form["name"], "version": form["version"], "license": "declared in the form",
            "weights": "open" if form["type"] == "open" else "closed", "params": {"declared": form["params"]} if form["params"] else {}, "text_format": "plain"}
    (Path(directory) / "metadata.json").write_text(json.dumps(meta), encoding="utf-8")
