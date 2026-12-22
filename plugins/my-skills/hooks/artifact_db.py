"""One shape for artifact database writes, whichever tool made them.

The desktop app replaced the ArtifactData tool with mcp__claude-artifacts__db_write, db_write_files and
db_str_replace on December 21, 2026. Those calls carry a slug, a `collection/id` path and a list of ops,
so a check keyed on ArtifactData stops seeing the writes. `normalize` turns the new calls into the
ArtifactData shape the checks already read, and passes ArtifactData itself through unchanged.
"""
PREFIX = "mcp__claude-artifacts__"
OPS = {"set": "set", "merge": "update", "update": "update", "delete": "delete"}


def _doc(path):
    collection, _, doc_id = str(path or "").strip("/").rpartition("/")
    return {"collection": collection, "doc_id": doc_id}


def normalize(name, tool_input):
    """The call as ArtifactData would have made it, or None when it isn't an artifact database write."""
    ti = tool_input if isinstance(tool_input, dict) else {}
    if name == "ArtifactData":
        return ti
    if not str(name or "").startswith(PREFIX):
        return None
    slug = str(ti.get("slug") or "")
    tool = name[len(PREFIX):]
    if tool == "db_str_replace":
        return {"action": "str_replace", "url": slug, "field": ti.get("field"), "old_str": ti.get("old_str"),
                "new_str": ti.get("new_str"), **_doc(ti.get("path"))}
    if tool not in ("db_write", "db_write_files"):
        return None
    writes = []
    for w in ti.get("ops" if tool == "db_write" else "files") or []:
        if isinstance(w, dict):
            writes.append({"op": OPS.get(w.get("op")), **_doc(w.get("path")),
                           **{k: w[k] for k in ("data", "file_path") if k in w}})
    return {"action": "batch", "url": slug, "writes": writes}
