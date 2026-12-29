# Windows sign-in

Start the local reporting relay when the current user signs in. This optional shortcut starts the dedicated PostgreSQL 17 cluster on loopback if stopped, then synchronizes the latest committed DataOps batch every 15 seconds. Keep the [DirectQuery report](live.md) open for visual refresh. No login screen automation, Windows service, administrator account, web server, file watcher or cloud gateway is installed.

## Prepare once

Finish [local setup](live.md). Use a trusted, stable local checkout and a dedicated virtual environment with requirements-live.txt. Keep the checkout, interpreter, PostgreSQL binaries, cluster, local data and profile writable only by trusted users. Do not run downloaded changes from an untrusted checkout at sign-in. Use the existing database with SCRAM authentication on port 58216. The cluster must belong to the signed-in user.

Create a private folder outside Git. In it save settings.json using absolute paths to your own installation, for example

```json
{
  "bin": "C:/DataOps/pgsql/bin",
  "cluster": "C:/DataOps/private/pgdata",
  "source": "C:/DataOps/private/demo",
  "writer_file": "C:/DataOps/private/writer"
}
```

The source must contain the initialized reports.sqlite. The writer file contains only the ops_writer password in plain text. Restrict that file and its parent directory to your own Windows account. Never use an administrator password. Power BI uses the separate reader. Verify the relay with the same database and local dataset first. Do not run the manual watcher alongside this launcher.

## Install and verify

Run in a regular PowerShell session at the repository root. Adapt both paths.

```powershell
$params = @{ProfilePath='C:\DataOps\private\startup'; Pythonw='C:\DataOps\.venv\Scripts\pythonw.exe'}
.\scripts\windows_startup.ps1 @params -Mode Install
.\scripts\windows_startup.ps1 @params -Mode Check
.\scripts\windows_startup.ps1 @params -Mode Start
Get-Content -LiteralPath (Join-Path $params.ProfilePath 'status.json')
```

The [installer](../scripts/windows_startup.ps1) refuses to replace an unrelated shortcut. Check verifies the shortcut. Confirm Windows Startup Apps allows it. The [worker](../windows_relay.py) holds one exclusive lock per profile. The status timestamp should move forward at each poll. Check for published or unchanged. A retry state means the previous reporting snapshot may be stale. Check relay.log, local server logs, source and permissions. Sensitive details stay out of the relay log. Keep server logs private and monitor disk usage.

## Stop and roll back

Run `.\scripts\windows_startup.ps1 @params -Mode Disable`. It moves only the matching shortcut into the private profile and requests a cooperative stop. Allow the current operation to finish. PostgreSQL remains independent and the portable PBIX is still available. To resume after an intentional stop, review the cause and archive the stop.requested marker before installing again. Sign-in depends on the same file paths remaining available. A user sign-in is required.

The Windows lab verified shortcut launch, duplicate suppression, cold start of an isolated cluster, a synthetic change and reversal, and replay. The machine was not rebooted for the test.
