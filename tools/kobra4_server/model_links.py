"""Model page links (Printables, Thingiverse, MakerWorld) → the model files.

- Printables: its public GraphQL API (api.printables.com/graphql/) lists a model's files (`print(id) { stls }`) and
  gives a temporary download link for each (`getDownloadLink`).
- Thingiverse: its API (api.thingiverse.com/things/<id>/files) needs an app token: the user's own, from
  thingiverse.com/developers ("thingiverse_token" in the options).
- MakerWorld: no public download; the page shows a button to open it in the browser, and the downloaded file is opened
  with (or shared to) the app.

Both sites sit behind Cloudflare, which sometimes refuses programs (403). Nothing tries to get around that: the
answer is then the same as for MakerWorld, download on the phone and use "Compartir"."""

import json
import re
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "Kobra4Server (+https://github.com/chema6785/OrcaSlicer-Kobra4)"
PRINTABLES_API = "https://api.printables.com/graphql/"
THINGIVERSE_API = "https://api.thingiverse.com"
PHONE_HINT = "Descárgalo en el móvil desde la página del modelo y toca el archivo descargado, o usa «Compartir» → Kobra 4."


class LinkError(ValueError):
    pass


def site_of(url: str):
    """("printables" | "thingiverse" | "makerworld", model id) for a model page link, or None for any other link."""
    parts = urllib.parse.urlsplit(url.strip())
    host = (parts.hostname or "").lower()
    if host.endswith("printables.com"):
        m = re.search(r"/model/(\d+)", parts.path)
        return ("printables", m.group(1)) if m else None
    if host.endswith("thingiverse.com"):
        m = re.search(r"thing:(\d+)", parts.path) or re.search(r"/things?/(\d+)", parts.path)
        return ("thingiverse", m.group(1)) if m else None
    if host.endswith("makerworld.com") or host.endswith("makerworld.com.cn"):
        m = re.search(r"/models/(\d+)", parts.path)
        return ("makerworld", m.group(1) if m else "")
    return None


def _open(req, timeout=30):
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        if e.code in (403, 429, 503):
            raise LinkError(f"La web no deja descargar desde el PC ahora mismo ({e.code}). {PHONE_HINT}")
        if e.code in (401,):
            raise LinkError("La web no aceptó la clave. Revisa la clave de Thingiverse en las opciones del programa.")
        if e.code == 404:
            raise LinkError("No se encontró ese modelo (¿es privado o lo han borrado?)")
        raise LinkError(f"La web respondió {e.code}. {PHONE_HINT}")
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise LinkError(f"No se pudo abrir la página del modelo ({e}). {PHONE_HINT}")


def _graphql(query: str, variables: dict, opener=_open):
    req = urllib.request.Request(PRINTABLES_API, data=json.dumps({"query": query, "variables": variables}).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": USER_AGENT})
    answer = opener(req)
    if not isinstance(answer, dict) or answer.get("errors"):
        raise LinkError(f"Printables no dio los archivos del modelo. {PHONE_HINT}")
    return answer.get("data") or {}


def printables_files(model_id: str, extensions: tuple, opener=_open) -> tuple:
    """(model name, [(file name, url)]) of a Printables model."""
    data = _graphql("query ModelFiles($id: ID!) { print(id: $id) { id name stls { id name fileSize } } }",
                    {"id": str(model_id)}, opener)
    model = data.get("print")
    if not model:
        raise LinkError("No se encontró ese modelo en Printables (¿es privado o lo han borrado?)")
    files = [f for f in model.get("stls") or [] if str(f.get("name", "")).lower().endswith(extensions)]
    if not files:
        raise LinkError(f"El modelo de Printables no tiene STL/3MF/OBJ/STEP. {PHONE_HINT}")
    out = []
    for f in files:
        link = _graphql("mutation Link($id: ID!, $modelId: ID!, $fileType: DownloadFileTypeEnum!, "
                        "$source: DownloadSourceEnum!) { getDownloadLink(id: $id, printId: $modelId, "
                        "fileType: $fileType, source: $source) { ok output { link } } }",
                        {"id": str(f["id"]), "modelId": str(model_id), "fileType": "stl", "source": "model_detail"},
                        opener).get("getDownloadLink") or {}
        url = (link.get("output") or {}).get("link")
        if url:
            out.append((f["name"], url))
    if not out:
        raise LinkError(f"Printables no dio el enlace de descarga. {PHONE_HINT}")
    return model.get("name") or f"printables-{model_id}", out


def thingiverse_files(thing_id: str, token: str, extensions: tuple, opener=_open) -> tuple:
    if not token:
        raise LinkError("Para bajar de Thingiverse desde el PC hace falta tu clave de app de Thingiverse "
                        "(thingiverse.com/developers → crea una app → «App Token»), en las opciones del programa. "
                        + PHONE_HINT)
    headers = {"Authorization": f"Bearer {token}", "User-Agent": USER_AGENT}
    thing = opener(urllib.request.Request(f"{THINGIVERSE_API}/things/{thing_id}", headers=headers))
    files = opener(urllib.request.Request(f"{THINGIVERSE_API}/things/{thing_id}/files", headers=headers))
    files = [f for f in files if isinstance(f, dict) and str(f.get("name", "")).lower().endswith(extensions)] \
        if isinstance(files, list) else []
    if not files:
        raise LinkError(f"El modelo de Thingiverse no tiene STL/3MF/OBJ/STEP. {PHONE_HINT}")
    name = thing.get("name") if isinstance(thing, dict) else ""
    return name or f"thing-{thing_id}", [(f["name"], f.get("download_url") or f.get("public_url")) for f in files
                                         if f.get("download_url") or f.get("public_url")]


def resolve(url: str, extensions: tuple, thingiverse_token: str = "", opener=_open):
    """None for a link that is not a model page; else (model name, [(file name, url)], headers for the downloads).
    Raises LinkError with the reason, in Spanish."""
    site = site_of(url)
    if not site:
        return None
    kind, model_id = site
    if kind == "makerworld":
        raise LinkError("MakerWorld no deja descargar desde otros programas. " + PHONE_HINT)
    if kind == "printables":
        name, files = printables_files(model_id, extensions, opener)
        return name, files, {"User-Agent": USER_AGENT}
    name, files = thingiverse_files(model_id, thingiverse_token, extensions, opener)
    return name, files, {"User-Agent": USER_AGENT, "Authorization": f"Bearer {thingiverse_token}"}
