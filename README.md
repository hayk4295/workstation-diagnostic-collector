# Workstation Diagnostic Collector

Collect a read-only JSON support snapshot with OS release and architecture, logical CPU count, selected filesystem free space, and optional selected service status. Unlike a general inventory agent, it does not collect hostname, username, IP, serial number, running processes, environment variables, file content, or service command output. It does not start, stop, or reconfigure services.

Requires Python 3.10+. OS and disk views use Python's standard library. Optional service status uses local systemctl on Linux (when systemd is available) or PowerShell Get-Service on Windows. Other platforms report the service feature as not supported. The collector limits exact-name service queries to ten per run and three seconds each.

    python diagnostics.py
    python diagnostics.py --output workstation-report.json

On Windows, to check your own spooler:

    python diagnostics.py --service Spooler --min-free-percent 10

On Linux with systemd, choose a known authorized service, for example:

    python diagnostics.py --service systemd-journald --min-free-percent 10

By default disk space means the volume containing your current directory. Use `--disk-path` for another existing directory. Its name is not written to the snapshot. Reports flag observations for review and return 0 on collection success, even if a service is stopped or unavailable. Return code 2 means bad input or an output failure. An output file must be new. Review reports before sharing, because exact service names and OS details may still be sensitive.

## Exercise

Run a baseline report on your workstation, then add one service known on your system and compare outputs. Try a high disk threshold such as 99 and verify it adds a review note without changing the filesystem.

## Tests

    python -m unittest discover -v

The base snapshot is tested on the current host through the CLI. The test suite supplies simulated OS command results for service-specific branches. The example JSON is synthetic.
