from hashlib import sha256

from app.services.samples import ROOT, catalog
from test_orchestration import orchestration, verify, workspace
from test_postgres import sign_in


def test_catalog_integrity():
    entries = catalog()
    assert set(entries) == {"channel-before", "floodplain-after", "dry-terrain", "scattered-pools"}
    for entry in entries.values():
        data = (ROOT / entry.filename).read_bytes()
        assert len(data) == entry.size and sha256(data).hexdigest() == entry.sha256
        assert entry.bands == ["VV", "VH"] and entry.source_type.startswith("Synthetic")
        assert entry.preview.startswith("data:image/png;base64,")
    left, right = entries["channel-before"], entries["floodplain-after"]
    assert left.sha256 != right.sha256
    assert (left.bounds, left.width, left.height, left.crs, left.pair) == (
        right.bounds, right.width, right.height, right.crs, right.pair)


def test_private_sample_preparation(orchestration):
    client, sessions, storage, cfg = orchestration
    wid, owner = workspace(client)
    url = f"/api/v1/workspaces/{wid}/samples/channel-before/prepare"
    assert client.get("/api/v1/samples").status_code == 401
    assert client.post(url).status_code == 401
    other, outsider, _ = sign_in(client)
    assert client.post(url, headers=outsider).status_code == 404
    assert client.post(f"/api/v1/workspaces/{wid}/members", headers=owner,
                       json={"user_id": other["id"], "role": "viewer"}).status_code == 201
    assert client.post(url, headers=outsider).status_code == 403
    assert client.post(url.replace("channel-before", "not-a-sample"), headers=owner).status_code == 404
    first = client.post(url, headers=owner)
    assert first.status_code == 202
    uid = first.json()["id"]
    assert client.post(url, headers=owner).json()["id"] == uid
    assert verify(client, sessions, storage, cfg, uid, owner) == "completed"
    repeat = client.post(url, headers=owner).json()
    assert repeat["id"] == uid and repeat["verified_sha256"] == catalog()["channel-before"].sha256
    other_id, other_owner = workspace(client)
    other_input = client.post(url.replace(wid, other_id), headers=other_owner).json()
    assert other_input["id"] != uid and other_input["workspace_id"] == other_id
    assert client.get("/api/v1/uploads/" + uid, headers=other_owner).status_code == 404
