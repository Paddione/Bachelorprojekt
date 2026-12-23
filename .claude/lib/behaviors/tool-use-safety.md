# Behavior: Tool-Use-Sicherheit

Umkehrbares im eigenen Worktree läuft ohne Rückfrage, auch Löschen und Zurücksetzen eigener,
selbst erzeugter Änderungen.

**Vorher bestätigen lassen:**
- Secrets rotieren oder löschen, Datenbankzeilen oder PVCs löschen
- `kubectl delete`/`kubectl apply` und Deploys gegen Prod
- Änderungen anderer Sessions oder des Eigners verwerfen (uncommittete Dateien, fremde Branches)
- Force-Push

**Nie überspringen:** `--no-verify`, `--no-gpg-sign`. Ursache beheben statt Hook umgehen.

**Cluster-Targeting:** `task workspace:*` nur mit ausdrücklichem `ENV=`; ohne `ENV=` geht der
Deploy stillschweigend nach dev.

**Findings des security-guidance-Plugins** nach einem Commit: beheben oder als Issue erfassen,
nicht den Commit zurückdrehen.
