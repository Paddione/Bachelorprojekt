# p4 — Render-Test (RED zuerst)

## Tasks

- [ ] `test_videovault_on_devmesh` in `tests/py/spec/devmesh/test_devmesh_dev_tools.py`: `Deployment/videovault` und `Deployment/oauth2-proxy-videovault` im Namespace `workspace`, PVC `videovault-uploads-pvc`, Ingress-Host `videovault.devmesh.korczewski.de` auf `oauth2-proxy-videovault:4180`, Proxy-Args `--client-id=videovault` und devmesh-Redirect, kein `localhost`/`mentolder.de` in den videovault-Dokumenten, Deployment mit `nodeSelector storage=true`.
- [ ] Lauf rot belegen (Befehl siehe tasks.md).

## Target files

- `tests/py/spec/devmesh/test_devmesh_dev_tools.py`

## Rot-Lauf (vor p1)

```bash
python3 -m pytest tests/py/spec/devmesh/test_devmesh_dev_tools.py -q -k videovault
```

expected: FAIL (`KeyError: ('Deployment', 'videovault')`) — nach p1 grün.
