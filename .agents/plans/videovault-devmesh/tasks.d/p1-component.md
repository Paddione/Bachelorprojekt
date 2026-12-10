# p1 — Component dev-local/components/videovault

## Tasks

- [ ] `kustomization.yaml` (kind Component): Ressourcen `../../../k3d/videovault-uploads-pvc.yaml`, `../../../k3d/videovault.yaml`, `oauth2-proxy.yaml`, `ingress.yaml`; Patch `nodeSelector: {storage: "true"}` auf `Deployment/videovault`.
- [ ] `oauth2-proxy.yaml` nach `dev-local/components/brain/brain.yaml` (Abschnitt oauth2-proxy-brain), Client `videovault`, Upstream `http://videovault:80`, Cookie `_oauth2_proxy_videovault`.
- [ ] `ingress.yaml` nach `dev-local/components/brain/ingress.yaml`, Host `videovault.${DEVMESH_DOMAIN}`.
- [ ] In `dev-local/core/kustomization.yaml` unter `components:` einhängen.
- [ ] Gate: RED-Test aus p4 grün, `bash scripts/devmesh/render-stack.sh core` Exit 0.

## Target files

- `dev-local/components/videovault/kustomization.yaml`
- `dev-local/components/videovault/oauth2-proxy.yaml`
- `dev-local/components/videovault/ingress.yaml`
- `dev-local/core/kustomization.yaml`
