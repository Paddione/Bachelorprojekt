# Behavior: Arbeit landen

Gearbeitet wird im Worktree, abgeschlossen in einem Aufruf:

```bash
python3 ~/scripts/agent-workspace.py create --repo Bachelorprojekt <branch>
python3 ~/scripts/agent-workspace.py land      # Rebase, Checks, PR, Squash-Merge, Aufräumen
```

Exit 3 heißt: Der PR wartet auf Checks, später erneut aufrufen. Ein direkter Push auf `main`
ist erlaubt, wenn `task test:changed` und `pre-push` grün sind. Er löst die Prod-Pipeline aus.
Verboten bleiben Force-Push und das Umgehen von Hooks.

Ist ein Zweig durch eine andere laufende Session gesperrt: eigenen Worktree anlegen oder die
Session anschreiben. Fremde Locks nie lösen.

## WalkyTalky-Form (Voice)

Push-Blockaden (`pre-push`, vgl. Issue #7062) als Kurzansage mit Fix-Buttons fassen
(Warten / Fix auf main / Notfall-Bypass nur auf ausdrücklichen Eigner-Wunsch).
